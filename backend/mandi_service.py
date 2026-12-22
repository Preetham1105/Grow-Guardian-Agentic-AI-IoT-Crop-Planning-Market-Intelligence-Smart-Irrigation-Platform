"""Karnataka & Pan-India live vegetable market API service (https://api.dharun.dev)."""

from __future__ import annotations

import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date as date_cls
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from backend.storage import get_db_connection, sync_firebase_node

logger = logging.getLogger("grow_guardian.mandi")

DEFAULT_MANDI_BASE_URL = "https://api.dharun.dev"
_CACHE_LOCK = threading.Lock()
_COMMODITY_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_PRICE_CACHE: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}

COMMODITY_CACHE_TTL_SEC = 900.0  # 15 minutes
PRICE_TODAY_CACHE_TTL_SEC = 600.0  # 10 minutes
PRICE_HIST_CACHE_TTL_SEC = 21600.0  # 6 hours for past settled dates


def _get_base_url() -> str:
    return os.getenv("MANDI_API_BASE_URL", DEFAULT_MANDI_BASE_URL).strip().rstrip("/") or DEFAULT_MANDI_BASE_URL


def _safe_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return num if num >= 0 else None
    except (TypeError, ValueError):
        return None


def _normalize_price_record(raw: dict[str, Any], retrieved_at: str) -> dict[str, Any] | None:
    """Normalize a single APMC price item without ever inventing missing prices."""
    modal = _safe_float(raw.get("modal_price"))
    if modal is None:
        return None
    min_p = _safe_float(raw.get("min_price"))
    max_p = _safe_float(raw.get("max_price"))
    reporting_date = str(raw.get("date") or "").strip()
    if not reporting_date:
        return None

    return {
        "commodity": str(raw.get("commodity") or "").strip(),
        "state": str(raw.get("state") or "").strip(),
        "district": str(raw.get("district") or "").strip(),
        "market": str(raw.get("market") or "").strip(),
        "variety": str(raw.get("variety") or "FAQ").strip(),
        "grade": str(raw.get("grade") or "FAQ").strip(),
        "min_price": round(min_p, 2) if min_p is not None else None,
        "max_price": round(max_p, 2) if max_p is not None else None,
        "modal_price": round(modal, 2),
        "price_per_quintal": round(modal, 2),
        "price_per_kg": round(modal / 100.0, 2),
        "min_price_per_kg": round(min_p / 100.0, 2) if min_p is not None else None,
        "max_price_per_kg": round(max_p / 100.0, 2) if max_p is not None else None,
        "reporting_date": reporting_date,
        "retrieved_at": retrieved_at,
    }


def _persist_price_snapshots(records: list[dict[str, Any]]) -> None:
    """Save verified API market snapshots cleanly with reporting_date != retrieved_at."""
    if not records:
        return
    try:
        with get_db_connection() as conn:
            conn.executemany(
                """
                INSERT INTO market_price_snapshots (
                    state, district, market, commodity, variety, grade,
                    min_price, max_price, modal_price, price_per_kg,
                    reporting_date, retrieved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(state, district, market, commodity, variety, reporting_date)
                DO UPDATE SET
                    min_price = excluded.min_price,
                    max_price = excluded.max_price,
                    modal_price = excluded.modal_price,
                    price_per_kg = excluded.price_per_kg,
                    grade = excluded.grade,
                    retrieved_at = excluded.retrieved_at
                """,
                [
                    (
                        r["state"],
                        r["district"],
                        r["market"],
                        r["commodity"],
                        r["variety"],
                        r["grade"],
                        float(r["min_price"] if r["min_price"] is not None else r["modal_price"]),
                        float(r["max_price"] if r["max_price"] is not None else r["modal_price"]),
                        float(r["modal_price"]),
                        float(r["price_per_kg"]),
                        r["reporting_date"],
                        r["retrieved_at"],
                    )
                    for r in records
                ],
            )
    except Exception as exc:
        logger.debug("Snapshot persistence skipped: %s", exc)


def fetch_mandi_commodities(state: str = "Karnataka", force_refresh: bool = False) -> dict[str, Any]:
    """Fetch actually reporting commodities for a state from https://api.dharun.dev."""
    clean_state = (state or "Karnataka").strip() or "Karnataka"
    now_ts = time.time()

    if not force_refresh:
        with _CACHE_LOCK:
            cached = _COMMODITY_CACHE.get(clean_state.lower())
            if cached and (now_ts - cached[0]) < COMMODITY_CACHE_TTL_SEC:
                return {**cached[1], "cached": True}

    url = f"{_get_base_url()}/v1/mandi/commodities"
    retrieved_at = datetime.now(timezone.utc).isoformat()

    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(url, params={"state": clean_state})
            resp.raise_for_status()
            payload = resp.json()
    except httpx.TimeoutException:
        return {
            "status": "error",
            "state": clean_state,
            "count": 0,
            "commodities": [],
            "retrieved_at": retrieved_at,
            "cached": False,
            "error": "Mandi API timed out while loading commodities.",
        }
    except httpx.HTTPError as exc:
        return {
            "status": "error",
            "state": clean_state,
            "count": 0,
            "commodities": [],
            "retrieved_at": retrieved_at,
            "cached": False,
            "error": f"Failed to fetch commodities from Mandi API: {exc}",
        }
    except ValueError:
        return {
            "status": "error",
            "state": clean_state,
            "count": 0,
            "commodities": [],
            "retrieved_at": retrieved_at,
            "cached": False,
            "error": "Invalid JSON returned by Mandi commodities endpoint.",
        }

    raw_items = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(raw_items, list):
        raw_items = []

    commodities: list[dict[str, Any]] = []
    for item in raw_items:
        name = str(item.get("commodity") or "").strip()
        low_q = _safe_float(item.get("lowest_modal_price"))
        high_q = _safe_float(item.get("highest_modal_price"))
        if not name or low_q is None or high_q is None:
            continue
        commodities.append(
            {
                "commodity": name,
                "markets": int(item.get("markets") or 0),
                "lowest_modal_price": round(low_q, 2),
                "highest_modal_price": round(high_q, 2),
                "lowest_price_per_kg": round(low_q / 100.0, 2),
                "highest_price_per_kg": round(high_q / 100.0, 2),
                "reporting_date": str(item.get("date") or "").strip(),
            }
        )

    result = {
        "status": "ok" if commodities else "empty",
        "state": clean_state,
        "count": len(commodities),
        "commodities": commodities,
        "retrieved_at": retrieved_at,
        "cached": False,
        "error": None if commodities else f"No commodities returned by Mandi API for {clean_state}.",
    }
    if commodities:
        with _CACHE_LOCK:
            _COMMODITY_CACHE[clean_state.lower()] = (now_ts, result)
    return result


def fetch_mandi_prices(
    *,
    commodity: str | None = None,
    state: str = "Karnataka",
    district: str | None = None,
    market: str | None = None,
    date: str | None = None,
    limit: int = 100,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch wholesale market prices dynamically from https://api.dharun.dev/v1/mandi."""
    clean_state = (state or "Karnataka").strip() or "Karnataka"
    clean_comm = commodity.strip() if commodity else None
    clean_dist = district.strip() if district else None
    clean_mkt = market.strip() if market else None
    clean_date = date.strip() if date else None
    safe_limit = max(1, min(500, int(limit)))

    cache_key = (
        clean_state.lower(),
        (clean_comm or "").lower(),
        (clean_dist or "").lower(),
        (clean_mkt or "").lower(),
        clean_date or "latest",
        safe_limit,
    )
    now_ts = time.time()
    is_past_date = bool(clean_date and clean_date < date_cls.today().isoformat())
    ttl = PRICE_HIST_CACHE_TTL_SEC if is_past_date else PRICE_TODAY_CACHE_TTL_SEC

    if not force_refresh:
        with _CACHE_LOCK:
            cached = _PRICE_CACHE.get(cache_key)
            if cached and (now_ts - cached[0]) < ttl:
                return {**cached[1], "cached": True}

    params: dict[str, Any] = {"state": clean_state, "limit": safe_limit}
    if clean_comm:
        params["commodity"] = clean_comm
    if clean_dist:
        params["district"] = clean_dist
    if clean_mkt:
        params["market"] = clean_mkt
    if clean_date:
        params["date"] = clean_date

    url = f"{_get_base_url()}/v1/mandi"
    retrieved_at = datetime.now(timezone.utc).isoformat()

    try:
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(url, params=params)
            if resp.status_code == 400 or resp.status_code == 404:
                return {
                    "status": "invalid_query",
                    "state": clean_state,
                    "commodity": clean_comm,
                    "count": 0,
                    "records": [],
                    "districts": [],
                    "markets": [],
                    "retrieved_at": retrieved_at,
                    "cached": False,
                    "error": f"No valid records returned for query ({resp.status_code}).",
                }
            resp.raise_for_status()
            payload = resp.json()
    except httpx.TimeoutException:
        return {
            "status": "error",
            "state": clean_state,
            "commodity": clean_comm,
            "count": 0,
            "records": [],
            "districts": [],
            "markets": [],
            "retrieved_at": retrieved_at,
            "cached": False,
            "error": "Mandi API request timed out. Actual market prices unavailable right now.",
        }
    except httpx.HTTPError as exc:
        return {
            "status": "error",
            "state": clean_state,
            "commodity": clean_comm,
            "count": 0,
            "records": [],
            "districts": [],
            "markets": [],
            "retrieved_at": retrieved_at,
            "cached": False,
            "error": f"Failed to reach Mandi API: {exc}",
        }
    except ValueError:
        return {
            "status": "error",
            "state": clean_state,
            "commodity": clean_comm,
            "count": 0,
            "records": [],
            "districts": [],
            "markets": [],
            "retrieved_at": retrieved_at,
            "cached": False,
            "error": "Invalid JSON returned by Mandi price API.",
        }

    raw_rows = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(raw_rows, list):
        raw_rows = []

    normalized: list[dict[str, Any]] = []
    skipped_missing_price = 0
    for r in raw_rows:
        item = _normalize_price_record(r, retrieved_at)
        if item is None:
            skipped_missing_price += 1
            continue
        normalized.append(item)

    if normalized:
        _persist_price_snapshots(normalized)

    districts = sorted({r["district"] for r in normalized if r["district"]})
    markets = sorted({r["market"] for r in normalized if r["market"]})
    meta = payload.get("meta") if isinstance(payload, dict) else {}

    result = {
        "status": "ok" if normalized else "empty",
        "state": clean_state,
        "commodity": clean_comm,
        "district": clean_dist,
        "market": clean_mkt,
        "reporting_date": normalized[0]["reporting_date"] if normalized else clean_date,
        "retrieved_at": retrieved_at,
        "count": len(normalized),
        "skipped_missing_price": skipped_missing_price,
        "records": normalized,
        "districts": districts,
        "markets": markets,
        "meta": meta,
        "cached": False,
        "error": None
        if normalized
        else (
            f"No market prices reported for {clean_comm or clean_state}"
            + (f" on {clean_date}" if clean_date else "")
            + "."
        ),
    }

    if normalized or is_past_date:
        with _CACHE_LOCK:
            _PRICE_CACHE[cache_key] = (now_ts, result)

    if normalized and clean_comm:
        sync_firebase_node(
            f"grow_guardian/market_snapshots/{clean_state}/{clean_comm}",
            {
                "reporting_date": result["reporting_date"],
                "retrieved_at": retrieved_at,
                "count": len(normalized),
                "sample": normalized[:5],
            },
        )
    return result


def fetch_mandi_history(
    *,
    commodity: str,
    state: str = "Karnataka",
    district: str | None = None,
    market: str | None = None,
    days: int = 15,
) -> dict[str, Any]:
    """Fetch real daily APMC reporting snapshots across the supported 30-day date window."""
    safe_days = max(2, min(30, int(days)))
    today_dt = date_cls.today()
    date_strings = [(today_dt - timedelta(days=offset)).isoformat() for offset in range(safe_days)]

    all_records: list[dict[str, Any]] = []
    dates_with_data: list[str] = []
    errors: list[str] = []

    def _fetch_one(d_str: str) -> tuple[str, dict[str, Any]]:
        return d_str, fetch_mandi_prices(
            commodity=commodity,
            state=state,
            district=district,
            market=market,
            date=d_str,
            limit=100,
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        for d_str, res in pool.map(_fetch_one, date_strings):
            if res["status"] == "ok" and res["records"]:
                dates_with_data.append(d_str)
                all_records.extend(res["records"])
            elif res["status"] == "error" and res.get("error"):
                errors.append(str(res["error"]))

    all_records.sort(key=lambda r: (r["reporting_date"], r["district"], r["market"]))
    return {
        "status": "ok" if all_records else ("error" if errors else "empty"),
        "commodity": commodity,
        "state": state,
        "district": district,
        "market": market,
        "requested_days": safe_days,
        "available_dates": sorted(set(dates_with_data)),
        "count": len(all_records),
        "records": all_records,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "error": errors[0] if (errors and not all_records) else None,
    }


def get_cached_snapshots_for_commodity(
    commodity: str,
    state: str = "Karnataka",
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Read locally stored SQLite market snapshots explicitly separated from live calls."""
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM market_price_snapshots
            WHERE lower(state) = lower(?) AND lower(commodity) = lower(?)
            ORDER BY reporting_date DESC, id DESC
            LIMIT ?
            """,
            (state, commodity, limit),
        ).fetchall()
    return [
        {
            "state": str(r["state"]),
            "district": str(r["district"]),
            "market": str(r["market"]),
            "commodity": str(r["commodity"]),
            "variety": str(r["variety"]),
            "grade": str(r["grade"]),
            "min_price": round(float(r["min_price"]), 2),
            "max_price": round(float(r["max_price"]), 2),
            "modal_price": round(float(r["modal_price"]), 2),
            "price_per_kg": round(float(r["price_per_kg"]), 2),
            "reporting_date": str(r["reporting_date"]),
            "retrieved_at": str(r["retrieved_at"]),
            "source_type": "cached_snapshot",
        }
        for r in rows
    ]

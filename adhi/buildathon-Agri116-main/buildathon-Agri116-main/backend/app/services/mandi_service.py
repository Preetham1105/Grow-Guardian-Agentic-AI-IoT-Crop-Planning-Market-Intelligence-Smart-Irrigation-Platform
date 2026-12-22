"""
Live Mandi Price Service integrating https://api.dharun.dev (AGMARKNET OGD feed).
Strict Rules:
- Never fabricate or hardcode vegetable prices.
- Clearly separate live API responses (is_live=True) from cached snapshots (is_live=False, is_cached=True).
- Store reporting date (from API) and retrieval timestamp separately.
- Cache historical daily queries across the API's 30-day window without inventing missing days.
"""
import asyncio
import hashlib
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.core.firebase_client import rtdb


# Short in-memory TTL cache to protect upstream API during rapid UI tab switches
_MEM_CACHE: Dict[str, tuple[datetime, Dict[str, Any]]] = {}
_MEM_TTL = timedelta(minutes=5)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        return round(num, 2) if num > 0 else None
    except (TypeError, ValueError):
        return None


def _cache_key(prefix: str, params: Dict[str, Any]) -> str:
    raw = prefix + "|" + "|".join(f"{k}={v}" for k, v in sorted(params.items()) if v is not None)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def _normalize_price_row(row: Dict[str, Any]) -> Dict[str, Any]:
    min_p = _safe_float(row.get("min_price"))
    max_p = _safe_float(row.get("max_price"))
    modal_p = _safe_float(row.get("modal_price"))
    price_per_kg = round(modal_p / 100.0, 2) if modal_p is not None else None
    return {
        "date": str(row.get("date") or ""),
        "state": str(row.get("state") or ""),
        "district": str(row.get("district") or ""),
        "market": str(row.get("market") or ""),
        "commodity": str(row.get("commodity") or ""),
        "variety": str(row.get("variety") or "Standard"),
        "grade": str(row.get("grade") or ""),
        "min_price": min_p,
        "max_price": max_p,
        "modal_price": modal_p,
        "price_per_quintal": modal_p,
        "price_per_kg": price_per_kg,
    }


async def fetch_commodities(state: str = "Karnataka") -> Dict[str, Any]:
    clean_state = state.strip() or settings.DEFAULT_MANDI_STATE
    c_key = _cache_key("commodities", {"state": clean_state})
    cached_mem = _MEM_CACHE.get(c_key)
    if cached_mem and (datetime.now(timezone.utc) - cached_mem[0]) < _MEM_TTL:
        return cached_mem[1]

    url = f"{settings.MANDI_API_BASE_URL.rstrip('/')}/v1/mandi/commodities"
    retrieved_at = _now_iso()
    try:
        async with httpx.AsyncClient(timeout=settings.MANDI_TIMEOUT_SECONDS) as client:
            resp = await client.get(url, params={"state": clean_state})
            resp.raise_for_status()
            payload = resp.json()

        raw_data = payload.get("data") or []
        meta = payload.get("meta") or {}
        if not isinstance(raw_data, list):
            raise ValueError("Unexpected API response format: 'data' is not a list.")

        commodities = []
        for item in raw_data:
            if not isinstance(item, dict) or not item.get("commodity"):
                continue
            low_m = _safe_float(item.get("lowest_modal_price"))
            high_m = _safe_float(item.get("highest_modal_price"))
            commodities.append(
                {
                    "commodity": str(item["commodity"]),
                    "markets": int(item.get("markets") or 0),
                    "lowest_modal_price": low_m,
                    "highest_modal_price": high_m,
                    "lowest_price_per_kg": round(low_m / 100.0, 2) if low_m is not None else None,
                    "highest_price_per_kg": round(high_m / 100.0, 2) if high_m is not None else None,
                    "date": str(item.get("date") or ""),
                }
            )

        reporting_date = max((c["date"] for c in commodities if c["date"]), default=None)
        result = {
            "status": "ok" if commodities else "empty",
            "is_live": True,
            "is_cached": False,
            "state": clean_state,
            "reporting_date": reporting_date,
            "retrieved_at": retrieved_at,
            "total": len(commodities),
            "meta": meta,
            "data": commodities,
            "error": None if commodities else f"No commodities reported for state '{clean_state}'.",
        }
        if commodities:
            _MEM_CACHE[c_key] = (datetime.now(timezone.utc), result)
            rtdb.set(f"market_cache/commodities/{c_key}", result)
        return result
    except Exception as exc:
        fb_cached = rtdb.get(f"market_cache/commodities/{c_key}")
        if isinstance(fb_cached, dict) and fb_cached.get("data"):
            return {
                **fb_cached,
                "status": "cached_fallback",
                "is_live": False,
                "is_cached": True,
                "error": f"Live API unavailable ({exc.__class__.__name__}); showing last cached commodities retrieved at {fb_cached.get('retrieved_at')}.",
            }
        return {
            "status": "error",
            "is_live": False,
            "is_cached": False,
            "state": clean_state,
            "reporting_date": None,
            "retrieved_at": retrieved_at,
            "total": 0,
            "meta": {},
            "data": [],
            "error": f"Failed to fetch live commodities from api.dharun.dev: {exc.__class__.__name__}: {exc}",
        }


async def fetch_mandi_prices(
    commodity: Optional[str] = None,
    state: Optional[str] = "Karnataka",
    district: Optional[str] = None,
    market: Optional[str] = None,
    target_date: Optional[str] = None,
    limit: int = 100,
) -> Dict[str, Any]:
    params: Dict[str, Any] = {"limit": min(max(1, limit), 500)}
    if commodity and commodity.strip().lower() not in {"all", ""}:
        params["commodity"] = commodity.strip()
    if state and state.strip().lower() not in {"all", ""}:
        params["state"] = state.strip()
    if district and district.strip().lower() not in {"all", ""}:
        params["district"] = district.strip()
    if market and market.strip().lower() not in {"all", ""}:
        params["market"] = market.strip()
    if target_date and target_date.strip():
        params["date"] = target_date.strip()

    c_key = _cache_key("prices", params)
    cached_mem = _MEM_CACHE.get(c_key)
    if cached_mem and (datetime.now(timezone.utc) - cached_mem[0]) < _MEM_TTL:
        return cached_mem[1]

    url = f"{settings.MANDI_API_BASE_URL.rstrip('/')}/v1/mandi"
    retrieved_at = _now_iso()
    try:
        async with httpx.AsyncClient(timeout=settings.MANDI_TIMEOUT_SECONDS) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()

        raw_data = payload.get("data") or []
        meta = payload.get("meta") or {}
        if not isinstance(raw_data, list):
            raise ValueError("Unexpected API response: 'data' is not a list.")

        rows = [_normalize_price_row(item) for item in raw_data if isinstance(item, dict)]
        reporting_dates = sorted({r["date"] for r in rows if r["date"]})
        districts = sorted({r["district"] for r in rows if r["district"]})
        markets = sorted({r["market"] for r in rows if r["market"]})

        result = {
            "status": "ok" if rows else "empty",
            "is_live": True,
            "is_cached": False,
            "query": params,
            "reporting_date": reporting_dates[-1] if reporting_dates else target_date,
            "retrieved_at": retrieved_at,
            "total": len(rows),
            "districts": districts,
            "markets": markets,
            "meta": meta,
            "data": rows,
            "error": (
                None
                if rows
                else f"No market price records returned by api.dharun.dev for {params}."
            ),
        }
        if rows:
            _MEM_CACHE[c_key] = (datetime.now(timezone.utc), result)
            rtdb.set(f"market_cache/prices/{c_key}", result)
        return result
    except Exception as exc:
        fb_cached = rtdb.get(f"market_cache/prices/{c_key}")
        if isinstance(fb_cached, dict) and fb_cached.get("data"):
            return {
                **fb_cached,
                "status": "cached_fallback",
                "is_live": False,
                "is_cached": True,
                "error": f"Live API unreachable ({exc.__class__.__name__}); displaying cached data retrieved at {fb_cached.get('retrieved_at')}.",
            }
        return {
            "status": "error",
            "is_live": False,
            "is_cached": False,
            "query": params,
            "reporting_date": None,
            "retrieved_at": retrieved_at,
            "total": 0,
            "districts": [],
            "markets": [],
            "meta": {},
            "data": [],
            "error": f"Mandi API request failed: {exc.__class__.__name__}: {exc}",
        }


async def fetch_mandi_history(
    commodity: str = "Tomato",
    state: str = "Karnataka",
    district: Optional[str] = None,
    market: Optional[str] = None,
    days: int = 15,
) -> Dict[str, Any]:
    """
    Retrieves actual daily records across the API's supported 30-day window using the `date` parameter.
    Only dates with actual reported API rows are included; never pretends a single day is history.
    """
    days = min(max(1, days), 30)
    today = date.today()
    date_strings = [(today - timedelta(days=offset)).isoformat() for offset in range(days - 1, -1, -1)]

    sem = asyncio.Semaphore(6)

    async def _get_day(d_str: str) -> Dict[str, Any]:
        async with sem:
            hist_key = _cache_key(
                "hist_day",
                {
                    "commodity": commodity,
                    "state": state,
                    "district": district or "",
                    "market": market or "",
                    "date": d_str,
                },
            )
            # Only rely on Firebase historical cache for dates strictly older than today
            if d_str < today.isoformat():
                cached_day = rtdb.get(f"market_history_cache/{hist_key}")
                if isinstance(cached_day, dict) and cached_day.get("checked") is True:
                    return cached_day

            res = await fetch_mandi_prices(
                commodity=commodity,
                state=state,
                district=district,
                market=market,
                target_date=d_str,
                limit=100,
            )
            day_entry = {
                "date": d_str,
                "checked": res["status"] in {"ok", "empty"},
                "is_live": res["is_live"],
                "retrieved_at": res["retrieved_at"],
                "rows": res["data"],
                "error": res.get("error"),
            }
            if day_entry["checked"] and d_str < today.isoformat() and res["data"]:
                rtdb.set(f"market_history_cache/{hist_key}", day_entry)
            return day_entry

    day_results = await asyncio.gather(*[_get_day(d) for d in date_strings])

    daily_series: List[Dict[str, Any]] = []
    raw_rows_count = 0
    errors: List[str] = []

    for entry in day_results:
        rows = entry.get("rows") or []
        if entry.get("error") and not rows:
            errors.append(f"{entry['date']}: {entry['error']}")
        if not rows:
            continue

        valid_modals = [r["modal_price"] for r in rows if r.get("modal_price") is not None]
        valid_mins = [r["min_price"] for r in rows if r.get("min_price") is not None]
        valid_maxs = [r["max_price"] for r in rows if r.get("max_price") is not None]
        if not valid_modals:
            continue

        avg_modal = round(sum(valid_modals) / len(valid_modals), 2)
        min_p = round(min(valid_mins), 2) if valid_mins else avg_modal
        max_p = round(max(valid_maxs), 2) if valid_maxs else avg_modal
        raw_rows_count += len(rows)

        daily_series.append(
            {
                "date": entry["date"],
                "markets_reporting": len(rows),
                "modal_price": avg_modal,
                "min_price": min_p,
                "max_price": max_p,
                "price_per_kg": round(avg_modal / 100.0, 2),
                "is_live": entry.get("is_live", False),
            }
        )

    pct_change = None
    direction = "insufficient_data"
    if len(daily_series) >= 2:
        first_p = daily_series[0]["modal_price"]
        last_p = daily_series[-1]["modal_price"]
        if first_p > 0:
            pct_change = round(((last_p - first_p) / first_p) * 100.0, 2)
            direction = "increasing" if pct_change > 2.0 else ("decreasing" if pct_change < -2.0 else "stable")

    return {
        "commodity": commodity,
        "state": state,
        "district": district,
        "market": market,
        "requested_days": days,
        "reporting_days_found": len(daily_series),
        "total_market_records": raw_rows_count,
        "trend_pct": pct_change,
        "trend_direction": direction,
        "series": daily_series,
        "retrieved_at": _now_iso(),
        "errors_summary": errors[:3] if not daily_series else [],
    }

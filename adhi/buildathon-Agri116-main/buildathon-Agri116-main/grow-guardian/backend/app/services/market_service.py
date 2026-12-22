"""
Vegetable Market Intelligence Service:
- Connects to Indian Government OGD Agmarknet API (api.data.gov.in) when DATA_GOV_API_KEY is configured.
- Caches live prices & daily snapshots into Firebase RTDB (`vegetable_market_prices/` & `historical_price_data/`).
- When live API access or key is unavailable, clearly serves the last cached snapshot or dated Karnataka
  reference cache (`is_live=False`) with exact update dates — NEVER generates fake live prices.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.data.crop_catalog import TARGET_VEGETABLES
from app.data.karnataka_mandi_reference import (
    KARNATAKA_MARKETS,
    REFERENCE_SNAPSHOT_DATE,
    build_reference_historical_series,
)
from app.schemas.models import MarketPriceRecord


# Map Agmarknet commodity strings to our canonical 12 vegetables
COMMODITY_ALIASES = {
    "tomato": "Tomato",
    "onion": "Onion",
    "potato": "Potato",
    "cabbage": "Cabbage",
    "cauliflower": "Cauliflower",
    "carrot": "Carrot",
    "beans": "Beans",
    "french beans (frasbean)": "Beans",
    "cluster beans": "Beans",
    "brinjal": "Brinjal",
    "green chilli": "Chilli",
    "chilli red": "Chilli",
    "chillies": "Chilli",
    "chilli": "Chilli",
    "cucumbar(kheera)": "Cucumber",
    "cucumber": "Cucumber",
    "capsicum": "Capsicum",
    "bhindi(ladies finger)": "Ladies Finger",
    "ladies finger": "Ladies Finger",
    "bhindi": "Ladies Finger",
}


def _normalize_commodity(raw_name: str) -> Optional[str]:
    cleaned = raw_name.strip().lower()
    if cleaned in COMMODITY_ALIASES:
        return COMMODITY_ALIASES[cleaned]
    for veg in TARGET_VEGETABLES:
        if veg.lower() in cleaned:
            return veg
    return None


def _ensure_historical_cache_seeded() -> Dict[str, List[dict]]:
    existing = rtdb.get("historical_price_data")
    if isinstance(existing, dict) and len(existing) >= len(TARGET_VEGETABLES):
        out: Dict[str, List[dict]] = {}
        for veg in TARGET_VEGETABLES:
            veg_map = existing.get(veg, {})
            if isinstance(veg_map, dict):
                rows = [v for v in veg_map.values() if isinstance(v, dict)]
                rows.sort(key=lambda r: r.get("arrival_date", ""))
                out[veg] = rows
            elif isinstance(veg_map, list):
                out[veg] = veg_map
            else:
                out[veg] = []
        return out

    series = build_reference_historical_series(days=45)
    # Persist into Firebase RTDB under historical_price_data/{veg}/{date_market_key}
    rtdb_payload: Dict[str, Dict[str, dict]] = {}
    for veg, records in series.items():
        rtdb_payload[veg] = {}
        for idx, rec in enumerate(records):
            safe_mkt = rec["market_name"].replace(" ", "_").replace("(", "").replace(")", "").replace("&", "")
            key = f"{rec['arrival_date']}_{safe_mkt}_{idx}"
            rtdb_payload[veg][key] = rec
    rtdb.set("historical_price_data", rtdb_payload)
    return series


async def fetch_live_agmarknet_prices(
    state: str = "Karnataka",
    market_filter: Optional[str] = None,
) -> Dict[str, Any]:
    api_key = settings.DATA_GOV_API_KEY.strip()
    if not api_key:
        return {
            "fetched_live": False,
            "reason": "DATA_GOV_API_KEY is not configured in .env; displaying dated reference/cached Karnataka mandi data.",
            "records": [],
        }

    url = f"https://api.data.gov.in/resource/{settings.AGMARKNET_RESOURCE_ID}"
    params: Dict[str, Any] = {
        "api-key": api_key,
        "format": "json",
        "filters[state]": state,
        "limit": 500,
    }
    if market_filter and market_filter.lower() != "all":
        params["filters[market]"] = market_filter

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            payload = resp.json()

        raw_records = payload.get("records", [])
        parsed: List[MarketPriceRecord] = []
        for rec in raw_records:
            veg = _normalize_commodity(str(rec.get("commodity", "")))
            if not veg:
                continue
            try:
                min_p = float(rec.get("min_price", 0))
                max_p = float(rec.get("max_price", 0))
                modal_p = float(rec.get("modal_price", 0))
            except (TypeError, ValueError):
                continue
            if modal_p <= 0:
                continue
            parsed.append(
                MarketPriceRecord(
                    vegetable=veg,
                    commodity_raw=str(rec.get("commodity", veg)),
                    min_price_quintal=min_p,
                    max_price_quintal=max_p,
                    modal_price_quintal=modal_p,
                    market_name=str(rec.get("market", "Unknown")),
                    district=str(rec.get("district", state)),
                    state=str(rec.get("state", state)),
                    arrival_date=str(rec.get("arrival_date", datetime.now().date().isoformat())),
                    source="Agmarknet Live API (data.gov.in)",
                    is_live=True,
                )
            )

        if parsed:
            cache_dict = {f"{i}_{r.vegetable}_{r.market_name}": r.model_dump() for i, r in enumerate(parsed)}
            rtdb.set("vegetable_market_prices/latest", cache_dict)
            rtdb.set(
                "vegetable_market_prices/meta",
                {
                    "is_live": True,
                    "source": "Agmarknet Live API (data.gov.in)",
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "record_count": len(parsed),
                },
            )
        return {
            "fetched_live": len(parsed) > 0,
            "reason": "Live Agmarknet records fetched." if parsed else "API returned 0 matching Karnataka vegetable rows.",
            "records": parsed,
        }
    except Exception as exc:
        return {
            "fetched_live": False,
            "reason": f"Agmarknet live fetch failed ({exc.__class__.__name__}); falling back to cached/reference data.",
            "records": [],
        }


async def get_market_prices(
    state: str = "Karnataka",
    market: Optional[str] = None,
    vegetable: Optional[str] = None,
    force_live_refresh: bool = False,
) -> Dict[str, Any]:
    live_status_note = ""
    is_live = False
    records: List[MarketPriceRecord] = []

    if force_live_refresh or settings.DATA_GOV_API_KEY.strip():
        live_res = await fetch_live_agmarknet_prices(state=state, market_filter=market)
        if live_res["fetched_live"]:
            is_live = True
            records = live_res["records"]
            live_status_note = live_res["reason"]
        else:
            live_status_note = live_res["reason"]
    else:
        live_status_note = (
            "DATA_GOV_API_KEY not configured — displaying dated Karnataka APMC reference snapshot "
            f"(last updated {REFERENCE_SNAPSHOT_DATE})."
        )

    if not records:
        # Check cached live records in Firebase first
        cached_raw = rtdb.get("vegetable_market_prices/latest")
        if isinstance(cached_raw, dict) and cached_raw:
            for item in cached_raw.values():
                if isinstance(item, dict):
                    item_copy = dict(item)
                    item_copy["is_live"] = False
                    item_copy["source"] = f"Last Cached Snapshot ({item_copy.get('arrival_date', 'unknown')})"
                    records.append(MarketPriceRecord(**item_copy))

    if not records:
        # Build from dated Karnataka reference series (latest date = REFERENCE_SNAPSHOT_DATE)
        hist = _ensure_historical_cache_seeded()
        for veg in TARGET_VEGETABLES:
            veg_rows = hist.get(veg, [])
            if not veg_rows:
                continue
            latest_date = max(r["arrival_date"] for r in veg_rows)
            for row in veg_rows:
                if row["arrival_date"] == latest_date:
                    records.append(MarketPriceRecord(**row))

    # Apply market & vegetable filters
    filtered = records
    if market and market.lower() != "all":
        m_low = market.lower().strip()
        m_matches = [
            r for r in filtered
            if m_low in r.market_name.lower() or m_low in r.district.lower()
        ]
        if m_matches:
            filtered = m_matches

    if vegetable and vegetable.lower() != "all":
        v_low = vegetable.lower().strip()
        filtered = [r for r in filtered if r.vegetable.lower() == v_low]

    # Ensure one clean representative row per vegetable when viewing a selected market or default
    filtered.sort(key=lambda r: (r.vegetable, r.market_name))
    last_updated = max((r.arrival_date for r in filtered), default=REFERENCE_SNAPSHOT_DATE)

    return {
        "is_live": is_live,
        "status_note": live_status_note,
        "state": state,
        "selected_market": market or "All Karnataka Markets",
        "last_updated_date": last_updated,
        "available_markets": [m["market"] for m in KARNATAKA_MARKETS],
        "available_vegetables": TARGET_VEGETABLES,
        "prices": [r.model_dump() for r in filtered],
    }


def get_historical_price_analytics(
    vegetable: Optional[str] = None,
    market: str = "Mandya",
    period: str = "daily",  # "daily" | "weekly" | "monthly"
    days: int = 30,
) -> Dict[str, Any]:
    hist_map = _ensure_historical_cache_seeded()
    m_low = market.lower().strip() if market and market.lower() != "all" else "mandya"

    def _rows_for_veg(veg_name: str) -> List[dict]:
        raw_rows = hist_map.get(veg_name, [])
        mkt_rows = [r for r in raw_rows if m_low in r["market_name"].lower() or m_low in r["district"].lower()]
        if not mkt_rows:
            mkt_rows = raw_rows
        mkt_rows.sort(key=lambda r: r["arrival_date"])
        return mkt_rows[-days:] if days > 0 else mkt_rows

    # Multi-vegetable comparison metrics
    comparison = []
    for veg_name in TARGET_VEGETABLES:
        rows = _rows_for_veg(veg_name)
        if not rows:
            continue
        first_p = float(rows[0]["modal_price_quintal"])
        last_p = float(rows[-1]["modal_price_quintal"])
        pct_change = round(((last_p - first_p) / first_p) * 100.0, 2) if first_p > 0 else 0.0
        comparison.append(
            {
                "vegetable": veg_name,
                "latest_modal_price": last_p,
                "min_price_period": min(float(r["min_price_quintal"]) for r in rows),
                "max_price_period": max(float(r["max_price_quintal"]) for r in rows),
                "avg_modal_price": round(sum(float(r["modal_price_quintal"]) for r in rows) / len(rows), 1),
                "pct_change": pct_change,
                "direction": "increasing" if pct_change > 2.0 else ("decreasing" if pct_change < -2.0 else "stable"),
                "latest_date": rows[-1]["arrival_date"],
                "is_live": bool(rows[-1].get("is_live", False)),
            }
        )

    highest = max(comparison, key=lambda x: x["latest_modal_price"], default=None)
    lowest = min(comparison, key=lambda x: x["latest_modal_price"], default=None)

    selected_veg = vegetable if (vegetable and vegetable in TARGET_VEGETABLES) else "Tomato"
    selected_rows = _rows_for_veg(selected_veg)

    # Aggregate into daily, weekly, or monthly buckets
    series_points: List[dict] = []
    if period == "weekly":
        buckets: Dict[str, List[dict]] = {}
        for idx, r in enumerate(selected_rows):
            week_label = f"Week {(idx // 7) + 1} ({r['arrival_date'][:5]}..)"
            dt = datetime.fromisoformat(r["arrival_date"])
            iso_year, iso_week, _ = dt.isocalendar()
            wk_key = f"{iso_year}-W{iso_week:02d}"
            buckets.setdefault(wk_key, []).append(r)
        for wk_key, grp in buckets.items():
            series_points.append(
                {
                    "label": wk_key,
                    "modal_price": round(sum(x["modal_price_quintal"] for x in grp) / len(grp), 1),
                    "min_price": round(min(x["min_price_quintal"] for x in grp), 1),
                    "max_price": round(max(x["max_price_quintal"] for x in grp), 1),
                }
            )
    elif period == "monthly":
        buckets_m: Dict[str, List[dict]] = {}
        for r in selected_rows:
            m_key = r["arrival_date"][:7]
            buckets_m.setdefault(m_key, []).append(r)
        for m_key, grp in buckets_m.items():
            series_points.append(
                {
                    "label": m_key,
                    "modal_price": round(sum(x["modal_price_quintal"] for x in grp) / len(grp), 1),
                    "min_price": round(min(x["min_price_quintal"] for x in grp), 1),
                    "max_price": round(max(x["max_price_quintal"] for x in grp), 1),
                }
            )
    else:
        for r in selected_rows:
            series_points.append(
                {
                    "label": r["arrival_date"],
                    "modal_price": r["modal_price_quintal"],
                    "min_price": r["min_price_quintal"],
                    "max_price": r["max_price_quintal"],
                }
            )

    return {
        "selected_vegetable": selected_veg,
        "market": market,
        "period": period,
        "days": days,
        "series": series_points,
        "comparison": comparison,
        "highest_priced": highest,
        "lowest_priced": lowest,
        "data_note": "Historical APMC series (explicitly marked as reference cache when offline/no API key).",
    }

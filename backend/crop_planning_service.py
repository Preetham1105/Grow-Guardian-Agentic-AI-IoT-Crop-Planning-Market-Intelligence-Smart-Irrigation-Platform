"""Regional Crop Distribution Tracker, Market Saturation Alerts, and Crop Rotation Logic."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.storage import (
    get_db_connection,
    get_farm_settings,
    record_alert,
    sync_firebase_node,
)

SATURATION_OVERSUPPLY_THRESHOLD_PCT = 35.0
SATURATION_WATCH_THRESHOLD_PCT = 25.0
MARKET_SATURATION_ALERT_CATEGORY = "MARKET SATURATION"

# Agronomic plant families for crop rotation intelligence (Karnataka vegetable focus)
CROP_FAMILY_MAP: dict[str, str] = {
    "Tomato": "Solanaceae",
    "Potato": "Solanaceae",
    "Brinjal": "Solanaceae",
    "Green Chilli": "Solanaceae",
    "Capsicum": "Solanaceae",
    "Beans": "Fabaceae",
    "Cabbage": "Brassicaceae",
    "Cauliflower": "Brassicaceae",
    "Onion": "Alliaceae",
    "Ladies Finger": "Malvaceae",
    "Bhindi(Ladies Finger)": "Malvaceae",
    "Carrot": "Apiaceae",
    "Cucumbar(Kheera)": "Cucurbitaceae",
}

# Beneficial Karnataka rotation targets conditioned on prior crop family
# (prev_family -> set of prioritized next-crop families)
BENEFICIAL_FAMILY_TRANSITIONS: dict[str, set[str]] = {
    "Solanaceae": {"Fabaceae", "Alliaceae", "Brassicaceae", "Apiaceae"},
    "Fabaceae": {"Solanaceae", "Brassicaceae", "Malvaceae"},
    "Brassicaceae": {"Fabaceae", "Solanaceae", "Alliaceae", "Malvaceae"},
    "Alliaceae": {"Solanaceae", "Fabaceae", "Brassicaceae", "Cucurbitaceae"},
    "Malvaceae": {"Fabaceae", "Brassicaceae", "Alliaceae", "Apiaceae", "Solanaceae"},
    "Apiaceae": {"Fabaceae", "Solanaceae", "Cucurbitaceae"},
    "Cucurbitaceae": {"Fabaceae", "Alliaceae", "Brassicaceae"},
}

DEFAULT_MANDYA_SEED: list[tuple[str, int]] = [
    ("Tomato", 124),
    ("Onion", 86),
    ("Beans", 38),
    ("Ladies Finger", 28),
    ("Cabbage", 24),
    ("Brinjal", 20),
]


def get_crop_family(crop_name: str) -> str:
    """Resolve plant botanical family for a crop name cleanly."""
    clean = (crop_name or "").strip()
    if clean in CROP_FAMILY_MAP:
        return CROP_FAMILY_MAP[clean]
    low = clean.lower()
    for k, fam in CROP_FAMILY_MAP.items():
        if k.lower() in low or low in k.lower():
            return fam
    return "Other"


def _normalize_region_key(state: str | None, district: str | None) -> tuple[str, str, str]:
    st = (state or "Karnataka").strip() or "Karnataka"
    dist = (district or "").strip() or "Mandya"
    return f"{st.lower()}::{dist.lower()}", st, dist


def seed_regional_distribution_if_empty(
    conn: Any,
    *,
    state: str = "Karnataka",
    district: str = "Mandya",
) -> None:
    """Seed realistic demo farmer counts ONLY when a region has no distribution rows yet."""
    region_key, clean_state, clean_dist = _normalize_region_key(state, district)
    cnt = int(
        conn.execute(
            "SELECT COUNT(*) FROM regional_crop_distribution WHERE region_key = ?",
            (region_key,),
        ).fetchone()[0]
    )
    if cnt > 0:
        return

    now_iso = datetime.now(timezone.utc).isoformat()
    # Slight deterministic variation by region hash so district switching reflects distinct local mixes
    shift = sum(ord(ch) for ch in clean_dist.lower()) % 5
    rows_to_insert: list[tuple[str, str, str, str, int, str]] = []
    for idx, (crop, base_cnt) in enumerate(DEFAULT_MANDYA_SEED):
        adjusted = max(10, base_cnt + (((idx + shift) % 3) - 1) * 4) if clean_dist.lower() != "mandya" else base_cnt
        rows_to_insert.append((region_key, clean_state, clean_dist, crop, adjusted, now_iso))

    conn.executemany(
        """
        INSERT OR IGNORE INTO regional_crop_distribution (
            region_key, state, district, crop_name, registered_farmers, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        rows_to_insert,
    )


def seed_rotation_history_if_empty(
    conn: Any,
    *,
    farmer_id: str | None = None,
    plot_id: str | None = None,
) -> None:
    """Seed initial sample plot rotation records ONLY when history table is completely empty."""
    total = int(conn.execute("SELECT COUNT(*) FROM crop_rotation_history").fetchone()[0])
    if total > 0:
        return

    farm = get_farm_settings(conn)
    f_name = farmer_id or farm.get("farmer_name") or "Ravi Kumar"
    p_name = plot_id or farm.get("farm_name") or "Mandya Polyhouse Plot #1"
    now_iso = datetime.now(timezone.utc).isoformat()

    samples = [
        (
            f_name,
            p_name,
            "Ladies Finger",
            "Zaid",
            2026,
            "2026-03-01",
            "2026-05-15",
            "5.1 t/acre uniform harvest with drip fertigation",
            now_iso,
        ),
        (
            f_name,
            p_name,
            "Onion",
            "Rabi",
            2025,
            "2025-10-15",
            "2026-02-05",
            "8.4 t/acre cured bulbs stored cleanly",
            now_iso,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO crop_rotation_history (
            farmer_id, plot_id, crop_name, season, year, start_date, end_date, yield_notes, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        samples,
    )


def get_regional_distribution_and_saturation(
    *,
    state: str = "Karnataka",
    district: str | None = None,
    oversupply_threshold_pct: float = SATURATION_OVERSUPPLY_THRESHOLD_PCT,
    watch_threshold_pct: float = SATURATION_WATCH_THRESHOLD_PCT,
    persist_alerts: bool = True,
) -> dict[str, Any]:
    """Return regional crop distribution breakdown and generate Market Saturation alerts."""
    region_key, clean_state, clean_dist = _normalize_region_key(state, district)

    with get_db_connection() as conn:
        seed_regional_distribution_if_empty(conn, state=clean_state, district=clean_dist)
        rows = conn.execute(
            """
            SELECT * FROM regional_crop_distribution
            WHERE region_key = ?
            ORDER BY registered_farmers DESC, crop_name ASC
            """,
            (region_key,),
        ).fetchall()

        total_farmers = sum(int(r["registered_farmers"]) for r in rows)
        distribution: list[dict[str, Any]] = []
        saturation_alerts: list[dict[str, Any]] = []
        by_crop: dict[str, dict[str, Any]] = {}

        for r in rows:
            crop = str(r["crop_name"])
            farmers = int(r["registered_farmers"])
            share_pct = round((farmers / total_farmers) * 100.0, 1) if total_farmers > 0 else 0.0

            if share_pct > oversupply_threshold_pct:
                status = "Oversaturated"
            elif share_pct > watch_threshold_pct:
                status = "Trending"
            else:
                status = "Balanced"

            item = {
                "crop_name": crop,
                "plant_family": get_crop_family(crop),
                "registered_farmers": farmers,
                "share_pct": share_pct,
                "status": status,
                "district": clean_dist,
                "state": clean_state,
                "updated_at": str(r["updated_at"]),
            }
            distribution.append(item)
            by_crop[crop.lower()] = item

            if share_pct > oversupply_threshold_pct:
                sev = "critical" if share_pct >= oversupply_threshold_pct + 7.0 else "warning"
                alert_obj = {
                    "crop_name": crop,
                    "share_pct": share_pct,
                    "registered_farmers": farmers,
                    "status": "Oversaturated",
                    "severity": sev,
                    "category": MARKET_SATURATION_ALERT_CATEGORY,
                    "title": f"Market Saturation Alert: {crop} ({share_pct:.1f}% Share)",
                    "message": (
                        f"{share_pct:.1f}% of registered farmers ({farmers}/{total_farmers}) in {clean_dist}, {clean_state} "
                        f"are cultivating {crop} (exceeds {oversupply_threshold_pct:.0f}% threshold). "
                        "High oversupply and harvest-window price drop risk — consider rotation alternatives."
                    ),
                }
                saturation_alerts.append(alert_obj)
                if persist_alerts:
                    record_alert(
                        conn,
                        device_id=f"REGIONAL_{clean_dist.upper()[:12]}",
                        severity=sev,
                        category=MARKET_SATURATION_ALERT_CATEGORY,
                        title=alert_obj["title"],
                        message=alert_obj["message"],
                    )
            elif share_pct > watch_threshold_pct:
                alert_obj = {
                    "crop_name": crop,
                    "share_pct": share_pct,
                    "registered_farmers": farmers,
                    "status": "Watch",
                    "severity": "warning",
                    "category": MARKET_SATURATION_ALERT_CATEGORY,
                    "title": f"Oversupply Watch: {crop} ({share_pct:.1f}% Share)",
                    "message": (
                        f"{crop} planting in {clean_dist} reached {share_pct:.1f}% ({farmers}/{total_farmers} farmers), "
                        f"crossing the {watch_threshold_pct:.0f}% watch threshold. Monitor Mandya/Karnataka APMC arrivals."
                    ),
                }
                saturation_alerts.append(alert_obj)
                if persist_alerts:
                    record_alert(
                        conn,
                        device_id=f"REGIONAL_{clean_dist.upper()[:12]}",
                        severity="warning",
                        category=MARKET_SATURATION_ALERT_CATEGORY,
                        title=alert_obj["title"],
                        message=alert_obj["message"],
                    )

    return {
        "status": "ok",
        "state": clean_state,
        "district": clean_dist,
        "region_label": f"{clean_dist}, {clean_state}",
        "total_registered_farmers": total_farmers,
        "thresholds": {
            "watch_pct": watch_threshold_pct,
            "oversupply_pct": oversupply_threshold_pct,
        },
        "distribution": distribution,
        "by_crop": by_crop,
        "saturation_alerts": saturation_alerts,
        "data_note": "Regional farmer registry breakdown (seeded simulation baseline until live FPO sync overrides).",
    }


def register_or_update_regional_crop(
    *,
    state: str = "Karnataka",
    district: str = "Mandya",
    crop_name: str,
    registered_farmers: int,
) -> dict[str, Any]:
    """Update farmer count for a crop in a region and recompute saturation alerts."""
    region_key, clean_state, clean_dist = _normalize_region_key(state, district)
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        seed_regional_distribution_if_empty(conn, state=clean_state, district=clean_dist)
        conn.execute(
            """
            INSERT INTO regional_crop_distribution (
                region_key, state, district, crop_name, registered_farmers, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(region_key, crop_name) DO UPDATE SET
                registered_farmers = excluded.registered_farmers,
                updated_at = excluded.updated_at
            """,
            (region_key, clean_state, clean_dist, crop_name.strip(), max(0, int(registered_farmers)), now_iso),
        )

    res = get_regional_distribution_and_saturation(state=clean_state, district=clean_dist, persist_alerts=True)
    sync_firebase_node(f"grow_guardian/regional_distribution/{clean_dist.lower()}", res)
    return res


def compute_market_risk(
    *,
    crop_name: str,
    distribution_by_crop: dict[str, dict[str, Any]],
    trend_change_pct: float | None,
    volatility_std: float | None = None,
    price_available: bool = True,
) -> tuple[str, str, float, str, bool]:
    """Derive Market Risk Level (Low / Moderate / High) from saturation share & Mandi volatility."""
    reg_entry = distribution_by_crop.get(crop_name.lower())
    share_pct = float(reg_entry["share_pct"]) if reg_entry else 4.0
    reg_status = str(reg_entry["status"]) if reg_entry else "Balanced"
    is_saturated = share_pct > SATURATION_OVERSUPPLY_THRESHOLD_PCT
    is_watch = share_pct > SATURATION_WATCH_THRESHOLD_PCT

    vol_drop = trend_change_pct is not None and trend_change_pct <= -6.0
    high_swing = trend_change_pct is not None and abs(trend_change_pct) >= 12.0
    high_spread = volatility_std is not None and volatility_std >= 450.0

    if is_saturated or (is_watch and (vol_drop or high_swing)):
        reasons = []
        if is_saturated:
            reasons.append(f"High regional saturation ({share_pct:.1f}% share > {SATURATION_OVERSUPPLY_THRESHOLD_PCT:.0f}%)")
        if vol_drop or high_swing:
            reasons.append(f"Mandi price swing ({trend_change_pct:+.1f}%)")
        return "High", "; ".join(reasons) or "Oversupplied in active region", share_pct, reg_status, is_saturated

    if is_watch or vol_drop or high_swing or high_spread or not price_available:
        reasons = []
        if is_watch:
            reasons.append(f"Trending acreage ({share_pct:.1f}% regional share)")
        if vol_drop or high_swing:
            reasons.append(f"Recent price movement ({trend_change_pct:+.1f}%)")
        if high_spread:
            reasons.append("High APMC price variance")
        if not price_available and not reasons:
            reasons.append("No live Mandi arrival quote today")
        return "Moderate", "; ".join(reasons) or "Moderate supply competition", share_pct, reg_status, False

    return (
        "Low",
        f"Balanced regional acreage ({share_pct:.1f}% share) & steady market conditions",
        share_pct,
        reg_status,
        False,
    )


def list_rotation_history(
    *,
    farmer_id: str | None = None,
    plot_id: str | None = None,
) -> dict[str, Any]:
    """List persisted historical crop cycles for the active farmer/plot."""
    with get_db_connection() as conn:
        farm = get_farm_settings(conn)
        target_farmer = farmer_id or farm.get("farmer_name") or "Ravi Kumar"
        seed_rotation_history_if_empty(conn, farmer_id=target_farmer, plot_id=plot_id or farm.get("farm_name"))

        rows = conn.execute(
            """
            SELECT * FROM crop_rotation_history
            WHERE lower(farmer_id) = lower(?)
            ORDER BY end_date DESC, year DESC, id DESC
            """,
            (target_farmer,),
        ).fetchall()
        if not rows:
            rows = conn.execute(
                "SELECT * FROM crop_rotation_history ORDER BY end_date DESC, year DESC, id DESC"
            ).fetchall()

    records = [
        {
            "id": int(r["id"]),
            "farmer_id": str(r["farmer_id"]),
            "plot_id": str(r["plot_id"]),
            "crop_name": str(r["crop_name"]),
            "plant_family": get_crop_family(str(r["crop_name"])),
            "season": str(r["season"]),
            "year": int(r["year"]),
            "start_date": str(r["start_date"]),
            "end_date": str(r["end_date"]),
            "yield_notes": str(r["yield_notes"]),
            "created_at": str(r["created_at"]),
        }
        for r in rows
    ]
    return {
        "status": "ok",
        "farmer_id": target_farmer,
        "count": len(records),
        "records": records,
    }


def add_rotation_history(
    *,
    farmer_id: str | None = None,
    plot_id: str | None = None,
    crop_name: str,
    season: str = "Kharif",
    year: int = 2026,
    start_date: str,
    end_date: str,
    yield_notes: str = "",
) -> dict[str, Any]:
    """Persist a historical crop cultivation entry and sync to Firebase RTDB."""
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        farm = get_farm_settings(conn)
        seed_rotation_history_if_empty(conn)
        clean_farmer = (farmer_id or farm.get("farmer_name") or "Ravi Kumar").strip()
        clean_plot = (plot_id or farm.get("farm_name") or "Mandya Polyhouse Plot #1").strip()
        cur = conn.execute(
            """
            INSERT INTO crop_rotation_history (
                farmer_id, plot_id, crop_name, season, year, start_date, end_date, yield_notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_farmer,
                clean_plot,
                crop_name.strip(),
                season.strip() or "Kharif",
                int(year),
                start_date,
                end_date,
                yield_notes.strip(),
                now_iso,
            ),
        )
        new_id = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM crop_rotation_history WHERE id = ?", (new_id,)).fetchone()

    record = {
        "id": int(row["id"]),
        "farmer_id": str(row["farmer_id"]),
        "plot_id": str(row["plot_id"]),
        "crop_name": str(row["crop_name"]),
        "plant_family": get_crop_family(str(row["crop_name"])),
        "season": str(row["season"]),
        "year": int(row["year"]),
        "start_date": str(row["start_date"]),
        "end_date": str(row["end_date"]),
        "yield_notes": str(row["yield_notes"]),
        "created_at": str(row["created_at"]),
    }
    sync_firebase_node(f"grow_guardian/crop_rotation_history/{new_id}", record)
    return record


def delete_rotation_history(record_id: int) -> bool:
    """Remove a historical rotation record."""
    with get_db_connection() as conn:
        cur = conn.execute("DELETE FROM crop_rotation_history WHERE id = ?", (record_id,))
        return cur.rowcount > 0


def evaluate_rotation_for_crop(
    crop_name: str,
    previous_cycles: list[dict[str, Any]],
) -> tuple[float, str, str]:
    """Compute crop rotation score delta, status ('beneficial'|'neutral'|'caution'), and farmer note."""
    if not previous_cycles:
        return 0.0, "neutral", "No previous cycle logged — standard crop hygiene applies."

    latest = previous_cycles[0]
    prev_crop = str(latest["crop_name"])
    prev_family = get_crop_family(prev_crop)
    cand_family = get_crop_family(crop_name)

    if crop_name.strip().lower() == prev_crop.strip().lower():
        return (
            -16.0,
            "caution",
            f"Mono-cropping warning: {prev_crop} was planted in the immediately preceding cycle ({latest['season']} {latest['year']}).",
        )

    # Check if either the most recent or previous 2 cycles share the exact same family
    recent_families = {get_crop_family(str(c["crop_name"])) for c in previous_cycles[:1]}
    if cand_family in recent_families and cand_family != "Other":
        return (
            -10.0,
            "caution",
            f"Same botanical family ({cand_family}) as recent {prev_crop} — increases soil pest/disease carryover.",
        )

    beneficial_next = BENEFICIAL_FAMILY_TRANSITIONS.get(prev_family, set())
    if cand_family in beneficial_next:
        if prev_family == "Fabaceae":
            bonus = 8.0
            detail = f"Recommended rotation after N-fixing legume {prev_crop}"
        elif cand_family == "Fabaceae":
            bonus = 8.0
            detail = f"Recommended legume rotation to replenish nitrogen after {prev_crop}"
        else:
            bonus = 6.0
            detail = f"Recommended rotation after {prev_crop} ({prev_family} -> {cand_family})"
        return bonus, "beneficial", detail

    return 2.0, "neutral", f"Acceptable sequence after {prev_crop} ({prev_family})."

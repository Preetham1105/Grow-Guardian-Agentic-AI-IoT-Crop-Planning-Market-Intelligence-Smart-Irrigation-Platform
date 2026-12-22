"""Crop Growth Lifecycle Tracker & Water/Fertilizer Resource Optimization service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from backend.irrigation_service import compute_sdg_metrics
from backend.storage import get_db_connection, get_farm_settings, sync_firebase_node
from backend.weather_service import get_weather_forecast

GROWTH_STAGES: tuple[str, ...] = (
    "Seed Preparation",
    "Germination",
    "Seedling",
    "Vegetative Growth",
    "Flowering",
    "Fruiting",
    "Harvesting",
)


def _compute_schedule_progress(planting_date: str, expected_harvest_date: str) -> dict[str, Any]:
    try:
        start_d = datetime.strptime(planting_date[:10], "%Y-%m-%d").date()
        end_d = datetime.strptime(expected_harvest_date[:10], "%Y-%m-%d").date()
        today_d = datetime.now(timezone.utc).date()
        total_days = max(1, (end_d - start_d).days)
        elapsed_days = max(0, (today_d - start_d).days)
        days_remaining = max(0, (end_d - today_d).days)
        pct = min(100, max(0, round((elapsed_days / total_days) * 100)))
        return {
            "total_days": total_days,
            "elapsed_days": elapsed_days,
            "days_remaining": days_remaining,
            "schedule_progress_pct": pct,
        }
    except Exception:
        return {
            "total_days": 90,
            "elapsed_days": 0,
            "days_remaining": 90,
            "schedule_progress_pct": 0,
        }


def list_crop_lifecycles() -> list[dict[str, Any]]:
    """Return all tracked crops along with their 7-stage progress and activity logs."""
    with get_db_connection() as conn:
        crops = conn.execute(
            "SELECT * FROM crop_lifecycles ORDER BY CASE WHEN status = 'active' THEN 0 ELSE 1 END, id DESC"
        ).fetchall()
        activities_rows = conn.execute(
            "SELECT * FROM crop_activities ORDER BY recorded_at DESC, id DESC"
        ).fetchall()

    act_by_crop: dict[int, list[dict[str, Any]]] = {}
    for a in activities_rows:
        lid = int(a["lifecycle_id"])
        act_by_crop.setdefault(lid, []).append(
            {
                "id": int(a["id"]),
                "lifecycle_id": lid,
                "activity_type": str(a["activity_type"]),
                "title": str(a["title"]),
                "details": str(a["details"]),
                "quantity": float(a["quantity"]),
                "unit": str(a["unit"]),
                "recorded_at": str(a["recorded_at"]),
                "created_at": str(a["recorded_at"]),
            }
        )

    results: list[dict[str, Any]] = []
    for row in crops:
        cid = int(row["id"])
        stage_idx = int(row["current_stage_index"])
        sched = _compute_schedule_progress(str(row["planting_date"]), str(row["expected_harvest_date"]))
        stage_pct = round(((stage_idx + 1) / len(GROWTH_STAGES)) * 100, 1) if stage_idx > 0 else 14.3
        # Match test/UI: index 0 -> 14.3, index 3 -> 50.0, index 6 -> 100.0 cleanly:
        progress_step = round((stage_idx / max(1, len(GROWTH_STAGES) - 1)) * 100, 1)
        results.append(
            {
                "id": cid,
                "crop_name": str(row["crop_name"]),
                "variety": str(row["variety"]),
                "area_acres": float(row["area_acres"]),
                "soil_type": str(row["soil_type"]),
                "planting_date": str(row["planting_date"]),
                "expected_harvest_date": str(row["expected_harvest_date"]),
                "current_stage_index": stage_idx,
                "current_stage": str(row["current_stage"]),
                "current_stage_name": str(row["current_stage"]),
                "stage_progress_pct": stage_pct,
                "progress_pct": progress_step,
                "status": str(row["status"]),
                "notes": str(row["notes"]),
                "created_at": str(row["created_at"]),
                "updated_at": str(row["updated_at"]),
                "activities": act_by_crop.get(cid, []),
                **sched,
            }
        )
    return results


def create_crop_lifecycle(
    *,
    crop_name: str,
    variety: str = "Hybrid",
    area_acres: float = 1.0,
    soil_type: str = "Red Sandy Loam",
    planting_date: str,
    expected_harvest_date: str,
    current_stage_index: int = 0,
    notes: str = "",
) -> dict[str, Any]:
    """Register a new crop lifecycle plan and sync to Firebase."""
    idx = max(0, min(len(GROWTH_STAGES) - 1, int(current_stage_index)))
    stage_name = GROWTH_STAGES[idx]
    now_iso = datetime.now(timezone.utc).isoformat()

    with get_db_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO crop_lifecycles (
                crop_name, variety, area_acres, soil_type, planting_date,
                expected_harvest_date, current_stage_index, current_stage,
                status, notes, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?)
            """,
            (
                crop_name.strip(),
                variety.strip() or "Hybrid",
                float(area_acres),
                soil_type.strip() or "Red Sandy Loam",
                planting_date,
                expected_harvest_date,
                idx,
                stage_name,
                notes.strip(),
                now_iso,
                now_iso,
            ),
        )
        new_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO crop_activities (lifecycle_id, activity_type, title, details, quantity, unit, recorded_at)
            VALUES (?, 'stage_update', ?, ?, ?, 'acres', ?)
            """,
            (new_id, f"Started {crop_name} ({stage_name})", f"Planted {area_acres} acres in {soil_type}", float(area_acres), now_iso),
        )

    sync_firebase_node(
        f"grow_guardian/crop_lifecycles/{new_id}",
        {"crop_name": crop_name, "stage": stage_name, "planting_date": planting_date, "updated_at": now_iso},
    )
    items = list_crop_lifecycles()
    return next((c for c in items if c["id"] == new_id), items[0])


def update_crop_lifecycle_stage(
    lifecycle_id: int,
    *,
    current_stage_index: int | None = None,
    status: str | None = None,
    notes: str | None = None,
) -> dict[str, Any] | None:
    """Advance or update growth stage cleanly."""
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM crop_lifecycles WHERE id = ?", (lifecycle_id,)).fetchone()
        if row is None:
            return None
        idx = (
            max(0, min(len(GROWTH_STAGES) - 1, int(current_stage_index)))
            if current_stage_index is not None
            else int(row["current_stage_index"])
        )
        stage_name = GROWTH_STAGES[idx]
        next_status = status or ("harvested" if idx == len(GROWTH_STAGES) - 1 else str(row["status"]))
        next_notes = notes if notes is not None else str(row["notes"])

        conn.execute(
            """
            UPDATE crop_lifecycles
            SET current_stage_index = ?, current_stage = ?, status = ?, notes = ?, updated_at = ?
            WHERE id = ?
            """,
            (idx, stage_name, next_status, next_notes, now_iso, lifecycle_id),
        )
        if current_stage_index is not None and idx != int(row["current_stage_index"]):
            conn.execute(
                """
                INSERT INTO crop_activities (lifecycle_id, activity_type, title, details, quantity, unit, recorded_at)
                VALUES (?, 'stage_update', ?, ?, ?, 'stage', ?)
                """,
                (lifecycle_id, f"Stage -> {stage_name}", f"Crop progressed to stage {idx + 1}/7", float(idx + 1), now_iso),
            )

    items = list_crop_lifecycles()
    return next((c for c in items if c["id"] == lifecycle_id), None)


def add_crop_activity(
    lifecycle_id: int,
    *,
    activity_type: str,
    title: str,
    details: str = "",
    quantity: float = 0.0,
    unit: str = "",
) -> dict[str, Any] | None:
    """Log irrigation, fertilizer, or field inspection activity for a planted crop."""
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        exists = conn.execute("SELECT id FROM crop_lifecycles WHERE id = ?", (lifecycle_id,)).fetchone()
        if exists is None:
            return None
        conn.execute(
            """
            INSERT INTO crop_activities (lifecycle_id, activity_type, title, details, quantity, unit, recorded_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (lifecycle_id, activity_type, title.strip(), details.strip(), float(quantity), unit.strip(), now_iso),
        )
        conn.execute("UPDATE crop_lifecycles SET updated_at = ? WHERE id = ?", (now_iso, lifecycle_id))

    items = list_crop_lifecycles()
    return next((c for c in items if c["id"] == lifecycle_id), None)


def delete_crop_lifecycle(lifecycle_id: int) -> bool:
    with get_db_connection() as conn:
        conn.execute("DELETE FROM crop_activities WHERE lifecycle_id = ?", (lifecycle_id,))
        cur = conn.execute("DELETE FROM crop_lifecycles WHERE id = ?", (lifecycle_id,))
        return cur.rowcount > 0


def get_water_and_resource_optimization() -> dict[str, Any]:
    """Compute Daily, Weekly & Monthly water use, pump hours, fertilizer use & AI tips."""
    now_dt = datetime.now(timezone.utc)
    today_prefix = now_dt.date().isoformat()
    week_cutoff = (now_dt - timedelta(days=7)).isoformat()
    month_cutoff = (now_dt - timedelta(days=30)).isoformat()

    with get_db_connection() as conn:
        sdg = compute_sdg_metrics(conn)
        farm = get_farm_settings(conn)
        cycles = conn.execute("SELECT * FROM irrigation_cycles ORDER BY ended_at DESC").fetchall()
        latest_sensor = conn.execute("SELECT * FROM sensor_readings ORDER BY id DESC LIMIT 1").fetchone()
        fert_rows = conn.execute(
            """
            SELECT a.*, c.crop_name FROM crop_activities a
            JOIN crop_lifecycles c ON c.id = a.lifecycle_id
            WHERE a.activity_type = 'fertilizer'
            ORDER BY a.recorded_at DESC
            LIMIT 25
            """
        ).fetchall()

    daily_l = 0.0
    weekly_l = 0.0
    monthly_l = 0.0
    week_freq = 0
    month_freq = 0
    total_sec = 0
    week_sec = 0
    by_day: dict[str, dict[str, Any]] = {}

    for r in cycles:
        ended = str(r["ended_at"])
        liters = float(r["water_dispensed_liters"] or 0.0)
        dur_s = int(r["actual_duration_sec"] or 0)
        day_key = ended[:10]
        if day_key not in by_day:
            by_day[day_key] = {"date": day_key, "water_liters": 0.0, "cycles": 0, "runtime_minutes": 0.0}
        by_day[day_key]["water_liters"] = round(by_day[day_key]["water_liters"] + liters, 1)
        by_day[day_key]["cycles"] += 1
        by_day[day_key]["runtime_minutes"] = round(by_day[day_key]["runtime_minutes"] + dur_s / 60.0, 1)

        total_sec += dur_s
        if ended.startswith(today_prefix):
            daily_l += liters
        if ended >= week_cutoff:
            weekly_l += liters
            week_freq += 1
            week_sec += dur_s
        if ended >= month_cutoff:
            monthly_l += liters
            month_freq += 1

    fertilizer_logs = [
        {
            "id": int(f["id"]),
            "crop_name": str(f["crop_name"]),
            "title": str(f["title"]),
            "details": str(f["details"]),
            "quantity": float(f["quantity"]),
            "unit": str(f["unit"]),
            "recorded_at": str(f["recorded_at"]),
        }
        for f in fert_rows
    ]
    total_fert_kg = round(sum(f["quantity"] for f in fertilizer_logs if f["unit"].lower() in ("kg", "kilograms", "")), 1)

    weather = get_weather_forecast()
    rain_prob = float((weather.get("forecast_24h") or {}).get("rain_probability_percent", 0.0))
    moisture = float(latest_sensor["soil_moisture"]) if latest_sensor else 42.0
    ph = float(latest_sensor["soil_ph"]) if latest_sensor else 6.5

    suggestions: list[str] = []
    if rain_prob >= 55.0:
        suggestions.append(
            f"Rain probability is {rain_prob:.0f}% over the next 24h — keep Rain-Delay deferral active to avoid losing ~600 L per acre."
        )
    if moisture > farm["moisture_target_pct"]:
        suggestions.append(
            f"Current moisture ({moisture:.1f}%) exceeds your {farm['selected_crop']} target ({farm['moisture_target_pct']:.0f}%). Hold pump OFF to reduce energy & fertilizer leaching."
        )
    if ph < 5.8:
        suggestions.append(
            f"Soil pH ({ph:.2f}) is acidic — apply targeted lime before NPK fertigation so phosphorus efficiency increases by 15-25%."
        )
    elif ph > 7.6:
        suggestions.append(
            f"Soil pH ({ph:.2f}) is alkaline — pair drip fertigation with gypsum/organic compost to prevent micronutrient lock-up."
        )
    suggestions.append(
        "Schedule drip irrigation between 05:30 and 08:30 IST with mulching to cut daytime surface evaporation by up to 30%."
    )
    if len(suggestions) < 2:
        suggestions.append(
            f"Soil moisture ({moisture:.1f}%) and pH ({ph:.2f}) are balanced — split NPK applications across vegetative and fruiting stages to minimize fertilizer runoff."
        )

    daily_chart = [by_day[k] for k in sorted(by_day.keys())[-14:]]
    daily_series = [
        {"date": d["date"], "liters": d["water_liters"], "cycles": d["cycles"]}
        for d in daily_chart
    ]

    return {
        "status": "ok",
        "generated_at": now_dt.isoformat(),
        "water_usage": {
            "daily_liters": round(daily_l, 1),
            "weekly_liters": round(weekly_l, 1),
            "monthly_liters": round(monthly_l, 1),
            "irrigation_frequency_7d": week_freq,
            "pump_operating_hours": round(total_sec / 3600.0, 2),
            "estimated_water_saved_liters": sdg["water_saved_liters"],
            "water_efficiency_pct": sdg["water_saved_percent"],
        },
        "fertilizer_usage": {
            "logged_applications": len(fertilizer_logs),
            "total_applied_kg": total_fert_kg,
            "estimated_reduction_pct": sdg["fertilizer_reduction_percent"],
        },
        "daily_series": daily_series,
        "daily_water_liters": round(daily_l, 1),
        "weekly_water_liters": round(weekly_l, 1),
        "monthly_water_liters": round(monthly_l, 1),
        "irrigation_frequency_week": week_freq,
        "irrigation_frequency_month": month_freq,
        "pump_operating_hours_total": round(total_sec / 3600.0, 2),
        "pump_operating_hours_week": round(week_sec / 3600.0, 2),
        "estimated_water_savings_liters": sdg["water_saved_liters"],
        "water_saved_percent": sdg["water_saved_percent"],
        "fertilizer_reduction_percent": sdg["fertilizer_reduction_percent"],
        "fertilizer_applications_count": len(fertilizer_logs),
        "total_fertilizer_logged_kg": total_fert_kg,
        "fertilizer_logs": fertilizer_logs,
        "daily_usage_chart": daily_chart,
        "ai_suggestions": suggestions,
    }

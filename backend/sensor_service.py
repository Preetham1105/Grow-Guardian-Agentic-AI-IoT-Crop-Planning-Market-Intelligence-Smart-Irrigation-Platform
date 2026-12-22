"""IoT sensor ingestion, connectivity detection, and telemetry history service."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from backend.storage import get_db_connection, get_farm_settings, sync_firebase_node

SENSOR_STALE_SEC = 180
SENSOR_OFFLINE_SEC = 600


def row_to_reading_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a SQLite sensor_readings row into a clean dictionary (no LDR fields)."""
    keys = row.keys()
    water_pct = (
        float(row["water_availability_pct"])
        if "water_availability_pct" in keys and row["water_availability_pct"] is not None
        else 78.0
    )
    is_sim = bool(row["is_simulated"]) if "is_simulated" in keys and row["is_simulated"] is not None else True
    return {
        "id": int(row["id"]),
        "device_id": str(row["device_id"]),
        "soil_moisture": round(float(row["soil_moisture"]), 1),
        "temperature": round(float(row["temperature"]), 1),
        "humidity": round(float(row["humidity"]), 1),
        "soil_ph": round(float(row["soil_ph"]), 2),
        "water_availability_pct": round(water_pct, 1),
        "data_source": "simulated" if is_sim else "actual_hardware",
        "is_simulated": is_sim,
        "pump_active": bool(row["pump_active"]),
        "pump_command": bool(row["pump_command"]),
        "duration_sec": int(row["duration_sec"]),
        "ai_summary": str(row["ai_summary"]),
        "created_at": str(row["created_at"]),
    }


def compute_connectivity_status(created_at_iso: str | None) -> dict[str, Any]:
    """Classify ESP32 node connectivity cleanly based on last sync age."""
    if not created_at_iso:
        return {"status": "offline", "seconds_since_sync": None, "label": "No Telemetry"}

    try:
        dt = datetime.fromisoformat(created_at_iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = max(0, int((datetime.now(timezone.utc) - dt).total_seconds()))
    except Exception:
        return {"status": "online", "seconds_since_sync": 0, "label": "Connected"}

    if age <= SENSOR_STALE_SEC:
        return {"status": "online", "seconds_since_sync": age, "label": "Connected"}
    if age <= SENSOR_OFFLINE_SEC:
        return {"status": "stale", "seconds_since_sync": age, "label": "Delayed"}
    return {"status": "offline", "seconds_since_sync": age, "label": "Offline"}


def get_recent_history(
    conn: sqlite3.Connection,
    *,
    device_id: str | None = None,
    limit: int = 30,
    range_window: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch chronological sensor readings optionally filtered by 24h / 7d / 30d window."""
    cutoff_iso: str | None = None
    if range_window == "24h":
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    elif range_window == "7d":
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    elif range_window == "30d":
        cutoff_iso = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()

    clauses: list[str] = []
    params: list[Any] = []
    if device_id:
        clauses.append("device_id = ?")
        params.append(device_id)
    if cutoff_iso:
        clauses.append("created_at >= ?")
        params.append(cutoff_iso)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = conn.execute(
        f"SELECT * FROM sensor_readings {where_sql} ORDER BY id DESC LIMIT ?",
        tuple(params),
    ).fetchall()
    return [row_to_reading_dict(r) for r in reversed(rows)]


def store_sensor_reading(
    conn: sqlite3.Connection,
    *,
    device_id: str,
    soil_moisture: float,
    temperature: float,
    humidity: float,
    soil_ph: float,
    water_availability_pct: float,
    is_simulated: bool,
    pump_active: bool,
    pump_command: bool,
    duration_sec: int,
    ai_summary: str,
    created_at: str,
) -> int:
    """Persist a reading in SQLite, update tank water availability, and mirror to Firebase."""
    cur = conn.execute(
        """
        INSERT INTO sensor_readings (
            device_id, soil_moisture, temperature, humidity,
            light_percent, light_lux, soil_ph, water_availability_pct,
            is_simulated, pump_active, pump_command, duration_sec,
            ai_summary, created_at
        ) VALUES (?, ?, ?, ?, 0.0, 0.0, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            device_id,
            float(soil_moisture),
            float(temperature),
            float(humidity),
            float(soil_ph),
            float(water_availability_pct),
            int(is_simulated),
            int(pump_active),
            int(pump_command),
            int(duration_sec),
            ai_summary,
            created_at,
        ),
    )
    reading_id = int(cur.lastrowid)

    conn.execute(
        "UPDATE farms SET water_availability_pct = ?, updated_at = ? WHERE id = 1",
        (float(water_availability_pct), created_at),
    )

    sync_firebase_node(
        f"grow_guardian/sensors/{device_id}/latest",
        {
            "id": reading_id,
            "device_id": device_id,
            "soil_moisture": round(float(soil_moisture), 1),
            "temperature": round(float(temperature), 1),
            "humidity": round(float(humidity), 1),
            "soil_ph": round(float(soil_ph), 2),
            "water_availability_pct": round(float(water_availability_pct), 1),
            "is_simulated": bool(is_simulated),
            "pump_active": bool(pump_active),
            "pump_command": bool(pump_command),
            "duration_sec": int(duration_sec),
            "created_at": created_at,
        },
    )
    return reading_id


def get_sensors_latest_payload(device_id: str | None = None) -> dict[str, Any]:
    """Return latest reading, previous reading, connectivity, and farm water tank context."""
    with get_db_connection() as conn:
        farm = get_farm_settings(conn)
        device_rows = conn.execute(
            "SELECT DISTINCT device_id FROM sensor_readings ORDER BY device_id ASC"
        ).fetchall()
        devices = [str(r["device_id"]) for r in device_rows]
        total_count = int(conn.execute("SELECT COUNT(*) FROM sensor_readings").fetchone()[0])

        if device_id:
            row = conn.execute(
                "SELECT * FROM sensor_readings WHERE device_id = ? ORDER BY id DESC LIMIT 1",
                (device_id,),
            ).fetchone()
            prev_row = conn.execute(
                "SELECT * FROM sensor_readings WHERE device_id = ? ORDER BY id DESC LIMIT 1 OFFSET 1",
                (device_id,),
            ).fetchone()
        else:
            row = conn.execute("SELECT * FROM sensor_readings ORDER BY id DESC LIMIT 1").fetchone()
            prev_row = conn.execute(
                "SELECT * FROM sensor_readings ORDER BY id DESC LIMIT 1 OFFSET 1"
            ).fetchone()

    if row is None:
        return {
            "has_data": False,
            "latest": None,
            "previous": None,
            "connectivity": compute_connectivity_status(None),
            "water_tank_liters": round(
                farm["tank_capacity_liters"] * (farm["water_availability_pct"] / 100.0), 0
            ),
            "tank_capacity_liters": farm["tank_capacity_liters"],
            "devices": devices,
            "total_readings": total_count,
        }

    latest_dict = row_to_reading_dict(row)
    water_l = round(
        farm["tank_capacity_liters"] * (latest_dict["water_availability_pct"] / 100.0), 0
    )
    return {
        "has_data": True,
        "latest": latest_dict,
        "previous": row_to_reading_dict(prev_row) if prev_row else None,
        "connectivity": compute_connectivity_status(latest_dict["created_at"]),
        "water_tank_liters": water_l,
        "tank_capacity_liters": farm["tank_capacity_liters"],
        "devices": devices,
        "total_readings": total_count,
    }

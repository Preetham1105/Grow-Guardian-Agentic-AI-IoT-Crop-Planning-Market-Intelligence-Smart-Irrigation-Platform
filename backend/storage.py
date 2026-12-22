"""Unified SQLite persistence and optional Firebase Realtime Database REST sync."""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger("grow_guardian.storage")

BASE_DIR = Path(__file__).resolve().parent


def get_db_path() -> Path:
    """Resolve the SQLite database path from env or default backend/agri_data.db."""
    configured = os.getenv("DATABASE_PATH", "agri_data.db").strip() or "agri_data.db"
    db_path = Path(configured)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path
    return db_path


@contextmanager
def get_db_connection() -> Iterator[sqlite3.Connection]:
    """Yield a thread-safe SQLite connection with row dictionary access."""
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """Safely add a column to an existing SQLite table if missing."""
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")


def init_db() -> None:
    """Create and migrate all Grow Guardian SQLite tables cleanly."""
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        conn.execute("PRAGMA journal_mode=WAL;")

        # 1. Farm configuration & settings
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS farms (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                farm_name TEXT NOT NULL DEFAULT 'Mandya Polyhouse Plot #1',
                farmer_name TEXT NOT NULL DEFAULT 'Ravi Kumar',
                location TEXT NOT NULL DEFAULT 'Mandya, Karnataka',
                state TEXT NOT NULL DEFAULT 'Karnataka',
                district TEXT NOT NULL DEFAULT 'Mandya',
                market TEXT NOT NULL DEFAULT 'Mandya APMC',
                selected_crop TEXT NOT NULL DEFAULT 'Tomato',
                moisture_trigger_pct REAL NOT NULL DEFAULT 42.0,
                moisture_target_pct REAL NOT NULL DEFAULT 62.0,
                max_runtime_safety_sec INTEGER NOT NULL DEFAULT 900,
                hardware_authorized INTEGER NOT NULL DEFAULT 0,
                water_availability_pct REAL NOT NULL DEFAULT 78.0,
                tank_capacity_liters INTEGER NOT NULL DEFAULT 5000,
                latitude REAL NOT NULL DEFAULT 12.52,
                longitude REAL NOT NULL DEFAULT 76.90,
                simulation_mode INTEGER NOT NULL DEFAULT 1,
                sensor_interval_sec INTEGER NOT NULL DEFAULT 10,
                updated_at TEXT NOT NULL
            );
            """
        )
        _ensure_column(conn, "farms", "latitude", "REAL NOT NULL DEFAULT 12.52")
        _ensure_column(conn, "farms", "longitude", "REAL NOT NULL DEFAULT 76.90")
        _ensure_column(conn, "farms", "simulation_mode", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "farms", "sensor_interval_sec", "INTEGER NOT NULL DEFAULT 10")
        conn.execute(
            """
            INSERT OR IGNORE INTO farms (id, updated_at) VALUES (1, ?);
            """,
            (now_iso,),
        )

        # 2. Sensor telemetry (keeps backward-compatible columns while removing active LDR usage)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                soil_moisture REAL NOT NULL,
                temperature REAL NOT NULL,
                humidity REAL NOT NULL,
                light_percent REAL NOT NULL DEFAULT 0.0,
                light_lux REAL NOT NULL DEFAULT 0.0,
                soil_ph REAL NOT NULL,
                water_availability_pct REAL NOT NULL DEFAULT 78.0,
                is_simulated INTEGER NOT NULL DEFAULT 1,
                pump_active INTEGER NOT NULL,
                pump_command INTEGER NOT NULL,
                duration_sec INTEGER NOT NULL DEFAULT 0,
                ai_summary TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        _ensure_column(
            conn, "sensor_readings", "water_availability_pct", "REAL NOT NULL DEFAULT 78.0"
        )
        _ensure_column(conn, "sensor_readings", "is_simulated", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "sensor_readings", "light_lux", "REAL NOT NULL DEFAULT 0.0")
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_sensor_device_created
            ON sensor_readings (device_id, id DESC);
            """
        )

        # 3. AI insights & crop recommendation snapshots
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_insights (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                reading_id INTEGER,
                device_id TEXT NOT NULL,
                engine_mode TEXT NOT NULL,
                fallback_reason TEXT,
                step1_field_assessment TEXT NOT NULL,
                step2_crop_plan TEXT NOT NULL,
                step3_irrigation_action TEXT NOT NULL,
                reasoning_trace TEXT NOT NULL,
                weather_snapshot TEXT NOT NULL,
                critical_alerts TEXT NOT NULL,
                ai_summary TEXT NOT NULL,
                pump_command INTEGER NOT NULL,
                duration_sec INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (reading_id) REFERENCES sensor_readings(id)
            );
            """
        )

        # 4. Pump control state (Auto / Manual / Human Approval + Emergency Stop interlock)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pump_control_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                control_mode TEXT NOT NULL DEFAULT 'auto',
                agent_mode TEXT NOT NULL DEFAULT 'auto',
                manual_pump_on INTEGER NOT NULL DEFAULT 0,
                manual_duration_sec INTEGER NOT NULL DEFAULT 300,
                active_pump_on INTEGER NOT NULL DEFAULT 0,
                active_duration_sec INTEGER NOT NULL DEFAULT 0,
                pump_started_at TEXT,
                trigger_source TEXT NOT NULL DEFAULT 'auto_ai',
                emergency_stop INTEGER NOT NULL DEFAULT 0,
                pending_approval INTEGER NOT NULL DEFAULT 0,
                pending_duration_sec INTEGER NOT NULL DEFAULT 0,
                pending_reason TEXT,
                updated_by TEXT NOT NULL DEFAULT 'system',
                updated_at TEXT NOT NULL
            );
            """
        )
        _ensure_column(conn, "pump_control_state", "agent_mode", "TEXT NOT NULL DEFAULT 'auto'")
        _ensure_column(conn, "pump_control_state", "active_pump_on", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(
            conn, "pump_control_state", "active_duration_sec", "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(conn, "pump_control_state", "pump_started_at", "TEXT")
        _ensure_column(
            conn, "pump_control_state", "trigger_source", "TEXT NOT NULL DEFAULT 'auto_ai'"
        )
        _ensure_column(conn, "pump_control_state", "emergency_stop", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(
            conn, "pump_control_state", "pending_approval", "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(
            conn, "pump_control_state", "pending_duration_sec", "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(conn, "pump_control_state", "pending_reason", "TEXT")

        conn.execute(
            """
            INSERT OR IGNORE INTO pump_control_state (
                id, control_mode, agent_mode, manual_pump_on, manual_duration_sec,
                active_pump_on, active_duration_sec, trigger_source, emergency_stop,
                pending_approval, pending_duration_sec, updated_by, updated_at
            ) VALUES (1, 'auto', 'auto', 0, 300, 0, 0, 'auto_ai', 0, 0, 0, 'system', ?);
            """,
            (now_iso,),
        )

        # 5. Irrigation cycles history
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS irrigation_cycles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                trigger_source TEXT NOT NULL,
                target_duration_sec INTEGER NOT NULL,
                actual_duration_sec INTEGER NOT NULL,
                water_dispensed_liters REAL NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                ended_at TEXT NOT NULL
            );
            """
        )

        # 6. Decision events ledger (deduplicated AI / Pump state transitions)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS decision_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                title TEXT NOT NULL,
                reason TEXT NOT NULL,
                soil_moisture REAL,
                temperature REAL,
                light_lux REAL DEFAULT 0.0,
                rain_prob REAL,
                duration_sec INTEGER NOT NULL DEFAULT 0,
                water_liters REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL
            );
            """
        )

        # 7. Market price snapshots (stores reporting_date separately from retrieved_at)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS market_price_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                state TEXT NOT NULL,
                district TEXT NOT NULL,
                market TEXT NOT NULL,
                commodity TEXT NOT NULL,
                variety TEXT NOT NULL,
                grade TEXT NOT NULL DEFAULT 'FAQ',
                min_price REAL NOT NULL,
                max_price REAL NOT NULL,
                modal_price REAL NOT NULL,
                price_per_kg REAL NOT NULL,
                reporting_date TEXT NOT NULL,
                retrieved_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_market_unique_snapshot
            ON market_price_snapshots (state, district, market, commodity, variety, reporting_date);
            """
        )

        # 8. Persistent Alerts table
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL DEFAULT 'ESP32_MANDYA_01',
                severity TEXT NOT NULL DEFAULT 'info',
                category TEXT NOT NULL DEFAULT 'system',
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                acknowledged INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            """
        )

        # 9. Crop Lifecycle & Growth Tracker tables
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS crop_lifecycles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                crop_name TEXT NOT NULL,
                variety TEXT NOT NULL DEFAULT 'Hybrid',
                area_acres REAL NOT NULL DEFAULT 1.0,
                soil_type TEXT NOT NULL DEFAULT 'Red Sandy Loam',
                planting_date TEXT NOT NULL,
                expected_harvest_date TEXT NOT NULL,
                current_stage_index INTEGER NOT NULL DEFAULT 0,
                current_stage TEXT NOT NULL DEFAULT 'Seed Preparation',
                status TEXT NOT NULL DEFAULT 'active',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS crop_activities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lifecycle_id INTEGER NOT NULL,
                activity_type TEXT NOT NULL,
                title TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                quantity REAL NOT NULL DEFAULT 0.0,
                unit TEXT NOT NULL DEFAULT '',
                recorded_at TEXT NOT NULL,
                FOREIGN KEY (lifecycle_id) REFERENCES crop_lifecycles(id) ON DELETE CASCADE
            );
            """
        )

        # 10. Regional Crop Distribution Tracker (for saturation & oversupply analytics)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS regional_crop_distribution (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                region_key TEXT NOT NULL,
                state TEXT NOT NULL DEFAULT 'Karnataka',
                district TEXT NOT NULL,
                crop_name TEXT NOT NULL,
                registered_farmers INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_regional_crop_unique
            ON regional_crop_distribution (region_key, crop_name);
            """
        )

        # 11. Historical Crop Rotation Records per Farmer / Plot
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS crop_rotation_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                farmer_id TEXT NOT NULL DEFAULT 'Ravi Kumar',
                plot_id TEXT NOT NULL DEFAULT 'Plot #1',
                crop_name TEXT NOT NULL,
                season TEXT NOT NULL DEFAULT 'Kharif',
                year INTEGER NOT NULL DEFAULT 2026,
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                yield_notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_rotation_farmer_plot
            ON crop_rotation_history (farmer_id, end_date DESC, id DESC);
            """
        )


def get_firebase_config() -> dict[str, Any]:
    """Return current Firebase Realtime Database configuration without exposing tokens."""
    url = os.getenv("FIREBASE_DB_URL", "").strip().rstrip("/")
    token = os.getenv("FIREBASE_AUTH_TOKEN", "").strip()
    configured = bool(url and url.startswith("https://") and "your-project" not in url.lower())
    return {
        "configured": configured,
        "firebase_db_url": url if configured else "",
        "has_auth_token": bool(token),
        "storage_mode": "firebase_and_sqlite" if configured else "sqlite_local",
    }


def _sync_worker(full_url: str, payload: dict[str, Any]) -> None:
    try:
        with httpx.Client(timeout=5.0) as client:
            client.put(full_url, json=payload)
    except Exception as exc:
        logger.debug("Firebase RTDB background sync skipped/failed: %s", exc)


def sync_firebase_node(node_path: str, payload: dict[str, Any]) -> bool:
    """Asynchronously mirror a document node to Firebase RTDB REST API when configured."""
    cfg = get_firebase_config()
    if not cfg["configured"]:
        return False

    clean_path = node_path.strip("/")
    token = os.getenv("FIREBASE_AUTH_TOKEN", "").strip()
    suffix = f"?auth={token}" if token else ""
    target_url = f"{cfg['firebase_db_url']}/{clean_path}.json{suffix}"

    thread = threading.Thread(
        target=_sync_worker,
        args=(target_url, payload),
        daemon=True,
    )
    thread.start()
    return True


def record_alert(
    conn: sqlite3.Connection,
    *,
    device_id: str = "ESP32_MANDYA_01",
    severity: str,
    category: str,
    title: str,
    message: str,
    created_at: str | None = None,
) -> None:
    """Insert an alert row unless the exact unacknowledged alert already leads the table."""
    ts = created_at or datetime.now(timezone.utc).isoformat()
    last_row = conn.execute(
        "SELECT title, message, acknowledged FROM alerts ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if (
        last_row is not None
        and not bool(last_row["acknowledged"])
        and str(last_row["title"]) == title
        and str(last_row["message"]) == message
    ):
        return

    conn.execute(
        """
        INSERT INTO alerts (device_id, severity, category, title, message, acknowledged, created_at)
        VALUES (?, ?, ?, ?, ?, 0, ?)
        """,
        (device_id, severity, category, title, message, ts),
    )
    sync_firebase_node(
        "grow_guardian/alerts/latest",
        {
            "device_id": device_id,
            "severity": severity,
            "category": category,
            "title": title,
            "message": message,
            "created_at": ts,
        },
    )


def get_farm_settings(conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    """Read farm profile, threshold settings, and Firebase status."""
    def _read(c: sqlite3.Connection) -> dict[str, Any]:
        row = c.execute("SELECT * FROM farms WHERE id = 1").fetchone()
        if row is None:
            return {
                "farm_name": "Mandya Polyhouse Plot #1",
                "farmer_name": "Ravi Kumar",
                "location": "Mandya, Karnataka",
                "state": "Karnataka",
                "district": "Mandya",
                "market": "Mandya APMC",
                "selected_crop": "Tomato",
                "moisture_trigger_pct": 42.0,
                "moisture_target_pct": 62.0,
                "max_runtime_safety_sec": 900,
                "hardware_authorized": False,
                "water_availability_pct": 78.0,
                "tank_capacity_liters": 5000,
                "latitude": 12.52,
                "longitude": 76.90,
                "simulation_mode": True,
                "sensor_interval_sec": 10,
            }
        keys = row.keys()
        return {
            "farm_name": str(row["farm_name"]),
            "farmer_name": str(row["farmer_name"]),
            "location": str(row["location"]),
            "state": str(row["state"]),
            "district": str(row["district"]),
            "market": str(row["market"]),
            "selected_crop": str(row["selected_crop"]),
            "moisture_trigger_pct": float(row["moisture_trigger_pct"]),
            "moisture_target_pct": float(row["moisture_target_pct"]),
            "max_runtime_safety_sec": int(row["max_runtime_safety_sec"]),
            "hardware_authorized": bool(row["hardware_authorized"]),
            "water_availability_pct": float(row["water_availability_pct"]),
            "tank_capacity_liters": int(row["tank_capacity_liters"]),
            "latitude": float(row["latitude"]) if "latitude" in keys else 12.52,
            "longitude": float(row["longitude"]) if "longitude" in keys else 76.90,
            "simulation_mode": bool(row["simulation_mode"]) if "simulation_mode" in keys else True,
            "sensor_interval_sec": int(row["sensor_interval_sec"]) if "sensor_interval_sec" in keys else 10,
            "updated_at": str(row["updated_at"]),
        }

    if conn is not None:
        return _read(conn)
    with get_db_connection() as c:
        return _read(c)

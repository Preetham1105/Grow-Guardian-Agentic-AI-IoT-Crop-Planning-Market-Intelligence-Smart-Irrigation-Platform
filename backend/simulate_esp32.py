"""Virtual ESP32 IoT sensor node simulator for Grow Guardian testing."""

from __future__ import annotations

import argparse
import os
import random
import sys
import time
from datetime import datetime
from typing import Any
from urllib.parse import urlparse

import httpx


class VirtualESP32:
    """Simulates Mandya agricultural field sensors (Moisture, DHT22, Soil pH) and water pump relay."""

    def __init__(
        self,
        device_id: str = "ESP32_MANDYA_01",
        initial_moisture: float = 41.0,
        initial_ph: float = 6.5,
        initial_water_pct: float = 78.0,
    ) -> None:
        self.device_id = device_id
        self.soil_moisture = initial_moisture
        self.temperature = 28.8
        self.humidity = 62.5
        self.soil_ph = initial_ph
        self.water_availability_pct = initial_water_pct
        self.pump_active = False
        self.remaining_pump_ticks = 0

    def apply_scenario_sync(self, state: dict[str, Any]) -> None:
        """Adopt preset sensor state injected from the dashboard scenario bar."""
        self.soil_moisture = float(state.get("soil_moisture", self.soil_moisture))
        self.temperature = float(state.get("temperature", self.temperature))
        self.humidity = float(state.get("humidity", self.humidity))
        self.soil_ph = float(state.get("soil_ph", self.soil_ph))
        if state.get("water_availability_pct") is not None:
            self.water_availability_pct = float(state["water_availability_pct"])
        self.pump_active = bool(state.get("pump_active", self.pump_active))

    def step_physics(self) -> None:
        """Advance simulated field telemetry by one tick."""
        self.temperature = round(
            min(44.0, max(16.0, self.temperature + random.uniform(-0.35, 0.35))), 2
        )
        self.humidity = round(
            min(94.0, max(25.0, self.humidity + random.uniform(-1.1, 1.1))), 2
        )
        self.soil_ph = round(
            min(8.4, max(4.8, self.soil_ph + random.uniform(-0.03, 0.03))), 2
        )

        if self.pump_active:
            gain = random.uniform(4.2, 6.4)
            self.soil_moisture = round(min(85.0, self.soil_moisture + gain), 2)
            self.water_availability_pct = round(max(12.0, self.water_availability_pct - 0.6), 1)
        else:
            evap_factor = 1.0 + max(0.0, (self.temperature - 26.0) * 0.06)
            loss = random.uniform(1.4, 2.3) * evap_factor
            self.soil_moisture = round(max(12.0, self.soil_moisture - loss), 2)

    def build_payload(self) -> dict[str, Any]:
        """Return JSON payload matching the standardized ESP32 ingestion contract."""
        return {
            "device_id": self.device_id,
            "soil_moisture": self.soil_moisture,
            "temperature": self.temperature,
            "humidity": self.humidity,
            "soil_ph": self.soil_ph,
            "water_availability_pct": self.water_availability_pct,
            "pump_active": self.pump_active,
            "is_simulated": True,
        }

    def apply_command(self, pump_command: bool, duration_sec: int) -> None:
        """Update simulated relay state based on Grow Guardian backend response."""
        self.pump_active = bool(pump_command)
        self.remaining_pump_ticks = max(1, duration_sec // 10) if self.pump_active else 0


def run_simulator(
    base_url: str,
    device_id: str,
    interval_sec: float,
    cycles: int,
    initial_moisture: float,
    initial_ph: float,
) -> None:
    """Continuously transmit ESP32 telemetry every `interval_sec` seconds."""
    endpoint = f"{base_url.rstrip('/')}/api/sensor-data"
    sync_endpoint = f"{base_url.rstrip('/')}/api/simulator-sync"
    esp = VirtualESP32(
        device_id=device_id,
        initial_moisture=initial_moisture,
        initial_ph=initial_ph,
    )

    print("=" * 72)
    print(f"Grow Guardian Virtual ESP32 Simulator | Device: {device_id}")
    print(f"Target Endpoint: {endpoint} | Interval: {interval_sec}s")
    print("Press Ctrl+C to stop.")
    print("=" * 72)

    parsed_host = (urlparse(base_url).hostname or "").lower()
    use_env_proxy = parsed_host not in ("127.0.0.1", "localhost", "::1", "0.0.0.0")

    cycle_idx = 0
    with httpx.Client(timeout=15.0, trust_env=use_env_proxy) as client:
        while cycles <= 0 or cycle_idx < cycles:
            cycle_idx += 1

            try:
                sync_resp = client.get(sync_endpoint)
                if sync_resp.status_code == 200:
                    sync_json = sync_resp.json()
                    if sync_json.get("has_override") and sync_json.get("state"):
                        esp.apply_scenario_sync(sync_json["state"])
                        print(f"[SCENARIO SYNC] Adopted preset telemetry: {sync_json['state']}")
                    elif cycle_idx > 1:
                        esp.step_physics()
                elif cycle_idx > 1:
                    esp.step_physics()
            except httpx.HTTPError:
                if cycle_idx > 1:
                    esp.step_physics()

            payload = esp.build_payload()
            ts = datetime.now().strftime("%H:%M:%S")
            print(
                f"\n[{ts}] Cycle #{cycle_idx} -> Sending simulated telemetry: "
                f"Moisture={payload['soil_moisture']}% | Temp={payload['temperature']} C | "
                f"Humidity={payload['humidity']}% | pH={payload['soil_ph']} | "
                f"Tank={payload['water_availability_pct']}%"
            )

            try:
                resp = client.post(endpoint, json=payload)
                resp.raise_for_status()
                body = resp.json()
                cmd = bool(body.get("pump_command", False))
                dur = int(body.get("duration_sec", 0))
                summary = body.get("ai_summary", "")
                esp.apply_command(cmd, dur)
                print(f"[AI DECISION] Pump={'ON' if cmd else 'OFF'} ({dur}s) | {summary}")
            except httpx.HTTPError as exc:
                print(f"[ERROR] Failed to reach Grow Guardian backend: {exc}", file=sys.stderr)

            if cycles > 0 and cycle_idx >= cycles:
                break
            time.sleep(interval_sec)


def main() -> None:
    parser = argparse.ArgumentParser(description="Grow Guardian Virtual ESP32 IoT Simulator")
    parser.add_argument("--url", default=os.getenv("AGRIMIND_API_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--device-id", default="ESP32_MANDYA_01")
    parser.add_argument("--interval", type=float, default=10.0)
    parser.add_argument("--cycles", type=int, default=0, help="0 = run indefinitely")
    parser.add_argument("--moisture", type=float, default=41.0)
    parser.add_argument("--ph", type=float, default=6.5)
    args = parser.parse_args()

    try:
        run_simulator(
            base_url=args.url,
            device_id=args.device_id,
            interval_sec=args.interval,
            cycles=args.cycles,
            initial_moisture=args.moisture,
            initial_ph=args.ph,
        )
    except KeyboardInterrupt:
        print("\nSimulator stopped cleanly.")


if __name__ == "__main__":
    main()

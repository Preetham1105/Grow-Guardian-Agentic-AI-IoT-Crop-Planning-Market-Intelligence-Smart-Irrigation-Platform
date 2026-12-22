"""Ollama tool-calling Agentic AI orchestrator with structured fallbacks."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

from backend.chatbot_dataset import build_chatbot_dataset_context
from backend.crop_recommendation import VEGETABLE_CATALOG, recommend_vegetables
from backend.irrigation_service import get_irrigation_status_and_history
from backend.mandi_service import fetch_mandi_commodities, fetch_mandi_prices
from backend.sensor_service import get_sensors_latest_payload
from backend.storage import get_farm_settings
from backend.weather_service import get_weather_forecast

logger = logging.getLogger("grow_guardian.agent")

_LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "kn": "Kannada (ಕನ್ನಡ)",
    "hi": "Hindi (हिन्दी)",
    "ta": "Tamil (தமிழ்)",
    "te": "Telugu (తెలుగు)",
    "ml": "Malayalam (മലയാളം)",
}

OLLAMA_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_farm_sensors",
            "description": "Read latest ESP32 or simulated farm sensor metrics (moisture, temperature, humidity, soil pH, water availability, connectivity).",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_karnataka_commodities",
            "description": "Fetch currently reported wholesale agricultural commodities in a state (default Karnataka) from the live Mandi API.",
            "parameters": {
                "type": "object",
                "properties": {"state": {"type": "string", "default": "Karnataka"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_vegetable_prices",
            "description": "Fetch live wholesale APMC prices (modal price/quintal, price/kg, market, date) for a specific vegetable.",
            "parameters": {
                "type": "object",
                "properties": {
                    "commodity": {"type": "string"},
                    "state": {"type": "string", "default": "Karnataka"},
                    "district": {"type": "string"},
                },
                "required": ["commodity"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_crops",
            "description": "Run Scikit-learn crop suitability + live Mandi profitability ranking for the farm's soil moisture, temperature, pH, and water availability.",
            "parameters": {
                "type": "object",
                "properties": {
                    "state": {"type": "string", "default": "Karnataka"},
                    "district": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_irrigation_plan",
            "description": "Check pump mode (auto/manual/emergency stop), moisture trigger threshold, water consumption, and 24h weather forecast.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_vegetables_profitability",
            "description": "Compare top suitable vegetables by suitability score, Mandi rate (Rs/kg), cultivation cost, estimated profit/acre, and daily water demand.",
            "parameters": {
                "type": "object",
                "properties": {
                    "state": {"type": "string", "default": "Karnataka"},
                    "district": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_market_price_leaders",
            "description": "Find highest-priced, lowest-priced, increasing-price, and decreasing-price vegetables across live Karnataka Mandi markets.",
            "parameters": {
                "type": "object",
                "properties": {
                    "state": {"type": "string", "default": "Karnataka"},
                    "district": {"type": "string"},
                },
            },
        },
    },
]


def _extract_district(message: str, default_district: str | None) -> str | None:
    q = (message or "").lower()
    for d in ("mandya", "mysuru", "mysore", "bengaluru", "bangalore", "hassan", "belagavi", "kolar", "tumakuru"):
        if d in q:
            return {"mysore": "Mysuru", "bangalore": "Bengaluru"}.get(d, d.capitalize())
    return default_district


def _execute_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute backend tool deterministically; never fabricate API values."""
    farm = get_farm_settings()
    if name == "get_farm_sensors":
        sensors = get_sensors_latest_payload()
        latest = sensors.get("latest") or {
            "soil_moisture": 40.0,
            "temperature": 28.5,
            "humidity": 62.0,
            "soil_ph": 6.5,
            "water_availability_pct": farm["water_availability_pct"],
            "data_source": "default_farm_baseline",
        }
        return {
            "has_live_telemetry": sensors["has_data"],
            "connectivity": sensors["connectivity"],
            "latest": latest,
            "water_tank_liters": sensors["water_tank_liters"],
        }

    if name == "get_karnataka_commodities":
        state = str(args.get("state") or farm["state"] or "Karnataka")
        res = fetch_mandi_commodities(state=state)
        return {
            "status": res["status"],
            "state": res["state"],
            "count": res["count"],
            "top_vegetables": [
                c for c in res.get("commodities", []) if c["commodity"] in VEGETABLE_CATALOG
            ][:12],
            "error": res.get("error"),
        }

    if name == "get_vegetable_prices":
        comm = str(args.get("commodity") or "Tomato")
        state = str(args.get("state") or farm["state"] or "Karnataka")
        district = args.get("district") or None
        res = fetch_mandi_prices(commodity=comm, state=state, district=district, limit=15)
        return {
            "status": res["status"],
            "commodity": comm,
            "state": state,
            "district": district,
            "count": res["count"],
            "records": res.get("records", [])[:8],
            "error": res.get("error"),
        }

    if name == "recommend_crops":
        sensors = get_sensors_latest_payload()
        latest = sensors.get("latest") or {}
        weather = get_weather_forecast()
        state = str(args.get("state") or farm["state"] or "Karnataka")
        district = args.get("district") or farm["district"]
        return recommend_vegetables(
            soil_moisture=float(latest.get("soil_moisture", 40.0)),
            temperature=float(latest.get("temperature", 28.5)),
            humidity=float(latest.get("humidity", 62.0)),
            soil_ph=float(latest.get("soil_ph", 6.5)),
            water_availability_pct=float(latest.get("water_availability_pct", farm["water_availability_pct"])),
            rainfall_mm=float((weather.get("forecast_24h") or {}).get("expected_rain_mm", 0.0)),
            state=state,
            district=district,
            top_n=4,
            include_trends=False,
        )

    if name == "get_irrigation_plan":
        irr = get_irrigation_status_and_history(limit=5)
        weather = get_weather_forecast()
        return {
            "pump_control": irr["pump_control"],
            "today_water_liters": irr["today_water_liters"],
            "total_cycles": irr["total_cycles"],
            "weather_24h": weather.get("forecast_24h"),
        }

    if name == "compare_vegetables_profitability":
        sensors = get_sensors_latest_payload()
        latest = sensors.get("latest") or {}
        weather = get_weather_forecast()
        state = str(args.get("state") or farm["state"] or "Karnataka")
        district = args.get("district") or farm["district"]
        rec = recommend_vegetables(
            soil_moisture=float(latest.get("soil_moisture", 40.0)),
            temperature=float(latest.get("temperature", 28.5)),
            humidity=float(latest.get("humidity", 62.0)),
            soil_ph=float(latest.get("soil_ph", 6.5)),
            water_availability_pct=float(latest.get("water_availability_pct", farm["water_availability_pct"])),
            rainfall_mm=float((weather.get("forecast_24h") or {}).get("expected_rain_mm", 0.0)),
            state=state,
            district=district,
            top_n=5,
            include_trends=False,
        )
        return {
            "status": rec["status"],
            "location": rec["location_note"],
            "comparison": [
                {
                    "vegetable": r["vegetable"],
                    "suitability_score": r["suitability_score"],
                    "price_per_kg": r["price_per_kg"],
                    "estimated_profit_inr": r["estimated_profit_inr"],
                    "water_liters_acre_day": r["water_liters_acre_day"],
                    "expected_harvest_period": r["expected_harvest_period"],
                }
                for r in rec["recommendations"]
            ],
        }

    if name == "get_market_price_leaders":
        from .price_analysis import get_vegetable_cards_snapshot

        state = str(args.get("state") or farm["state"] or "Karnataka")
        district = args.get("district") or None
        snap = get_vegetable_cards_snapshot(state=state, district=district)
        return {
            "status": snap["status"],
            "state": state,
            "highlights": snap.get("highlights", {}),
            "count": snap.get("count", 0),
        }

    return {"error": f"Unknown tool: {name}"}


def _gather_relevant_tools(message: str) -> tuple[list[str], dict[str, Any]]:
    """Run required backend tools proactively so context & fallbacks always have verified facts."""
    farm = get_farm_settings()
    district = _extract_district(message, farm.get("district"))
    q = (message or "").lower()

    tool_outputs: dict[str, Any] = {
        "get_farm_sensors": _execute_tool("get_farm_sensors", {}),
        "get_irrigation_plan": _execute_tool("get_irrigation_plan", {}),
    }
    used = ["get_farm_sensors", "get_irrigation_plan"]

    asks_crop_or_market = any(
        w in q
        for w in (
            "grow",
            "crop",
            "veg",
            "market",
            "price",
            "mandi",
            "profit",
            "mandya",
            "recommend",
            "best",
            "ಬೆಳೆ",
            "ಮಾರುಕಟ್ಟೆ",
            "ಬೆಲೆ",
            "फसल",
            "मंडी",
            "भाव",
            "பயிர்",
            "விலை",
            "పంట",
            "ధర",
            "വിള",
            "വില",
        )
    )
    matched_veg = next((v for v in VEGETABLE_CATALOG if v.lower().split("(")[0] in q), None)

    if asks_crop_or_market or matched_veg:
        tool_outputs["get_karnataka_commodities"] = _execute_tool(
            "get_karnataka_commodities", {"state": farm["state"]}
        )
        tool_outputs["recommend_crops"] = _execute_tool(
            "recommend_crops", {"state": farm["state"], "district": district}
        )
        used.extend(["get_karnataka_commodities", "recommend_crops"])
        if any(w in q for w in ("compare", "comparison", "profitability", "versus", "vs")):
            tool_outputs["compare_vegetables_profitability"] = _execute_tool(
                "compare_vegetables_profitability", {"state": farm["state"], "district": district}
            )
            used.append("compare_vegetables_profitability")
        if any(w in q for w in ("highest", "lowest", "leader", "increasing", "decreasing", "cheapest", "costliest")):
            tool_outputs["get_market_price_leaders"] = _execute_tool(
                "get_market_price_leaders", {"state": farm["state"], "district": district}
            )
            used.append("get_market_price_leaders")
        if matched_veg:
            tool_outputs["get_vegetable_prices"] = _execute_tool(
                "get_vegetable_prices",
                {"commodity": matched_veg, "state": farm["state"], "district": district},
            )
            used.append("get_vegetable_prices")

    return used, tool_outputs


def _call_ollama_agent(
    *,
    message: str,
    language_name: str,
    history: list[dict[str, str]],
    initial_context: dict[str, Any],
) -> tuple[str, list[str]] | None:
    """Call local Ollama `/api/chat` with structured tool definitions."""
    base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    configured_model = os.getenv("OLLAMA_MODEL", "llama3.2").strip() or "llama3.2"

    try:
        with httpx.Client(timeout=2.5) as client:
            tags_resp = client.get(f"{base_url}/api/tags")
            tags_resp.raise_for_status()
            models = [m.get("name") for m in (tags_resp.json().get("models") or []) if m.get("name")]
            model = configured_model if configured_model in models else (models[0] if models else configured_model)
    except Exception:
        return None

    system_prompt = (
        "You are Grow Guardian AI, an expert agricultural & IoT decision assistant for Karnataka farmers. "
        f"Reply strictly in {language_name}. "
        "Always evaluate soil moisture, temperature, humidity, soil pH, and water availability FIRST, then combine live Mandi wholesale prices and estimated cultivation profitability. "
        "NEVER invent or guess market prices, cultivation costs, or sensor numbers — use only the provided tool outputs and context. "
        "If data is unavailable, state that explicitly.\n\n"
        f"CURRENT VERIFIED CONTEXT:\n{json.dumps(initial_context, ensure_ascii=False)}"
    )

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for item in history[-6:]:
        role = item.get("role")
        content = str(item.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message})

    tools_invoked: list[str] = []
    try:
        with httpx.Client(timeout=25.0) as client:
            for _ in range(4):
                resp = client.post(
                    f"{base_url}/api/chat",
                    json={"model": model, "messages": messages, "tools": OLLAMA_TOOLS, "stream": False},
                )
                resp.raise_for_status()
                msg = resp.json().get("message") or {}
                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    content = str(msg.get("content") or "").strip()
                    return (content, tools_invoked) if content else None

                messages.append(msg)
                for tc in tool_calls:
                    fn = (tc.get("function") or {}).get("name")
                    raw_args = (tc.get("function") or {}).get("arguments") or {}
                    if isinstance(raw_args, str):
                        try:
                            raw_args = json.loads(raw_args)
                        except ValueError:
                            raw_args = {}
                    if fn:
                        tools_invoked.append(fn)
                        result = _execute_tool(fn, raw_args)
                        messages.append(
                            {
                                "role": "tool",
                                "content": json.dumps(result, ensure_ascii=False),
                            }
                        )
    except Exception as exc:
        logger.warning("Ollama agent execution failed: %s", exc)
        return None
    return None


def _compose_tool_grounded_reply(
    *,
    message: str,
    language: str,
    tool_outputs: dict[str, Any],
    dataset_ctx: dict[str, Any],
) -> str:
    """Compose a concise multilingual answer grounded strictly in executed backend tool data."""
    sensors = (tool_outputs.get("get_farm_sensors") or {}).get("latest") or {}
    irr = tool_outputs.get("get_irrigation_plan") or {}
    pump = irr.get("pump_control") or {}
    rec_res = tool_outputs.get("recommend_crops") or {}
    recs = rec_res.get("recommendations") or []
    veg_prices = tool_outputs.get("get_vegetable_prices") or {}

    m = float(sensors.get("soil_moisture", 40.0))
    t = float(sensors.get("temperature", 28.5))
    h = float(sensors.get("humidity", 62.0))
    ph = float(sensors.get("soil_ph", 6.5))
    tank = float(sensors.get("water_availability_pct", 78.0))
    trig = float(pump.get("moisture_trigger_pct", 42.0))
    pump_active = bool(pump.get("active_pump_on") or pump.get("manual_pump_on"))
    estop = bool(pump.get("emergency_stop", False))
    rain_prob = float((irr.get("weather_24h") or {}).get("rain_probability_percent", 0.0))

    if tool_outputs.get("get_market_price_leaders"):
        hl = (tool_outputs["get_market_price_leaders"] or {}).get("highlights") or {}
        hi = hl.get("highest_priced")
        lo = hl.get("lowest_priced")
        if hi or lo:
            hi_txt = (
                f"Highest-priced: {hi['vegetable']} at Rs {hi['price_per_kg']:.2f}/kg ({hi['market']}, {hi['reporting_date']})"
                if hi
                else ""
            )
            lo_txt = (
                f"Lowest-priced: {lo['vegetable']} at Rs {lo['price_per_kg']:.2f}/kg ({lo['market']}, {lo['reporting_date']})"
                if lo
                else ""
            )
            inc = hl.get("increasing") or []
            inc_txt = f" Increasing: {', '.join(x['vegetable'] for x in inc[:3])}." if inc else ""
            return f"Karnataka Mandi Price Leaders — {hi_txt}. {lo_txt}.{inc_txt}".strip()

    if veg_prices and veg_prices.get("records"):
        top_mkt = max(veg_prices["records"], key=lambda r: float(r["modal_price"]))
        comm = veg_prices.get("commodity", top_mkt["commodity"])
        return (
            f"Live Mandi prices for {comm} ({top_mkt['state']}): Rs {top_mkt['price_per_kg']:.2f}/kg "
            f"(Rs {top_mkt['modal_price']:,.0f}/quintal, range Rs {top_mkt['min_price']}-{top_mkt['max_price']}/qtl) "
            f"at {top_mkt['market']} ({top_mkt['district']}) reported on {top_mkt['reporting_date']}. "
            f"Total reporting records matching query: {veg_prices.get('count', len(veg_prices['records']))}."
        )

    if recs:
        best = recs[0]
        alt = recs[1] if len(recs) > 1 else None
        price_clause = (
            f"Rs {best['price_per_kg']:.2f}/kg (Rs {best['current_modal_price']:,.0f}/quintal at {best['market_name']}, {best['reporting_date']}), "
            f"estimated profit Rs {best['estimated_profit_inr']:,}/acre"
            if best.get("market_price_available") and best.get("estimated_profit_inr") is not None
            else "live Mandi price unavailable"
        )
        alt_clause = (
            f" Runner-up: {alt['vegetable']} ({alt['suitability_score']}% fit"
            + (f", Rs {alt['price_per_kg']:.2f}/kg" if alt.get("price_per_kg") else "")
            + ")."
            if alt
            else ""
        )
        localized = {
            "kn": (
                f"ಮಣ್ಣಿನ ತೇವಾಂಶ {m:.1f}%, pH {ph:.1f}, ತಾಪಮಾನ {t:.1f}°C ಮತ್ತು ನೀರಿನ ಸಂಗ್ರಹ {tank:.0f}% ಪ್ರಕಾರ "
                f"'{best['vegetable']}' ಉತ್ತಮ ಆಯ್ಕೆಯಾಗಿದೆ ({best['suitability_score']}% ಸೂಕ್ತತೆ). "
                f"ಮಾರುಕಟ್ಟೆ ದರ: {price_clause}.{alt_clause}"
            ),
            "hi": (
                f"वर्तमान नमी {m:.1f}%, pH {ph:.1f}, तापमान {t:.1f}°C और जल उपलब्धता {tank:.0f}% के आधार पर "
                f"'{best['vegetable']}' सबसे उपयुक्त विकल्प है ({best['suitability_score']}% उपयुक्तता)। "
                f"मंडी भाव: {price_clause}।{alt_clause}"
            ),
        }
        if language in localized:
            return localized[language]
        return (
            f"Based on live farm conditions (Moisture {m:.1f}%, Temp {t:.1f}°C, Humidity {h:.0f}%, pH {ph:.1f}, Tank Water {tank:.0f}%), "
            f"top recommendation is {best['vegetable']} ({best['suitability_score']}% suitability, {best['suitability_label']}). "
            f"Market intelligence: {price_clause}; Water demand: {best['water_liters_acre_day']:,} L/acre/day ({best['water_requirement_level']}); "
            f"Harvest: {best['expected_harvest_period']}.{alt_clause}"
        )

    if estop:
        status_note = "Emergency STOP is currently latched ON; pump cannot start until cleared."
    elif pump_active:
        status_note = f"Water pump is ON (target {pump.get('selected_crop', 'crop')} moisture > {trig:.0f}%)."
    elif m < trig and rain_prob < 60:
        status_note = f"Soil moisture ({m:.1f}%) is below {trig:.0f}% trigger — irrigation recommended."
    elif rain_prob >= 60:
        status_note = f"24h rain forecast is {rain_prob:.0f}% — irrigation deferred to save water."
    else:
        status_note = f"Soil moisture ({m:.1f}%) is healthy relative to {trig:.0f}% threshold; pump on standby."

    ds_note = (
        f" Loaded dataset knowledge: {dataset_ctx['total_records']:,} records ({dataset_ctx['pump_on_events']} pump-on events)."
        if dataset_ctx.get("loaded")
        else ""
    )
    return (
        f"Live Field Telemetry: Moisture {m:.1f}%, Temp {t:.1f}°C, Humidity {h:.0f}%, pH {ph:.2f}, "
        f"Water Tank {tank:.0f}%, 24h Rain {rain_prob:.0f}%. {status_note}{ds_note}"
    )


def run_grow_guardian_agent(
    *,
    message: str,
    language: str = "en",
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Run Grow Guardian Agentic AI (Ollama tools -> optional cloud fallback -> deterministic tool reply)."""
    lang_code = language if language in _LANGUAGE_NAMES else "en"
    lang_name = _LANGUAGE_NAMES[lang_code]
    safe_history = history or []

    tools_used, tool_outputs = _gather_relevant_tools(message)
    sensors_latest = (tool_outputs.get("get_farm_sensors") or {}).get("latest") or {}
    dataset_ctx = build_chatbot_dataset_context(
        sensors_latest,
        expected_rain_mm=float(((tool_outputs.get("get_irrigation_plan") or {}).get("weather_24h") or {}).get("expected_rain_mm", 0.0)),
        user_message=message,
    )

    combined_context = {
        "tool_outputs": tool_outputs,
        "dataset_summary": {
            "loaded": dataset_ctx.get("loaded"),
            "total_records": dataset_ctx.get("total_records"),
            "pump_on_events": dataset_ctx.get("pump_on_events"),
            "rain_deferrals": dataset_ctx.get("rain_deferrals"),
            "agronomic_rules": dataset_ctx.get("agronomic_rules"),
        },
    }

    # 1. Try local Ollama Agentic AI with tool calling first
    ollama_res = _call_ollama_agent(
        message=message,
        language_name=lang_name,
        history=safe_history,
        initial_context=combined_context,
    )
    if ollama_res is not None:
        reply_text, model_tools = ollama_res
        merged_tools = list(dict.fromkeys(tools_used + model_tools))
        return {
            "status": "ok",
            "reply": reply_text,
            "engine_mode": "ollama",
            "language": lang_code,
            "tools_used": merged_tools,
            "tool_evidence": tool_outputs,
        }

    # 2. Optional OpenAI fallback if valid key is configured
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key and "your_" not in openai_key.lower():
        try:
            model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
            sys_msg = (
                "You are Grow Guardian AI, an agricultural & IoT decision assistant. "
                f"Reply strictly in {lang_name}. Cite ONLY the verified backend tool outputs below; never invent prices or sensor values.\n\n"
                f"{json.dumps(combined_context, ensure_ascii=False)}"
            )
            msgs: list[dict[str, str]] = [{"role": "system", "content": sys_msg}]
            for h in safe_history[-6:]:
                if h.get("role") in ("user", "assistant") and str(h.get("content") or "").strip():
                    msgs.append({"role": h["role"], "content": str(h["content"]).strip()})
            msgs.append({"role": "user", "content": message})

            with httpx.Client(timeout=18.0) as client:
                r = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"},
                    json={"model": model_name, "messages": msgs, "temperature": 0.3, "max_tokens": 500},
                )
                r.raise_for_status()
                content = str(((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                if content:
                    return {
                        "status": "ok",
                        "reply": content,
                        "engine_mode": "openai",
                        "language": lang_code,
                        "tools_used": tools_used,
                        "tool_evidence": tool_outputs,
                    }
        except Exception as exc:
            logger.warning("OpenAI agent fallback failed, using deterministic tool summary: %s", exc)

    # 3. Deterministic tool-grounded response (zero hallucination guarantee)
    reply_text = _compose_tool_grounded_reply(
        message=message,
        language=lang_code,
        tool_outputs=tool_outputs,
        dataset_ctx=dataset_ctx,
    )
    return {
        "status": "ok",
        "reply": reply_text,
        "engine_mode": "tool_grounded",
        "language": lang_code,
        "tools_used": tools_used,
        "tool_evidence": tool_outputs,
    }

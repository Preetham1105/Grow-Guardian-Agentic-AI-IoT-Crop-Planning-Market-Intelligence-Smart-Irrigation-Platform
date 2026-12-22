"""
Agricultural Agentic AI Service using Ollama Local LLM (with structured tool calling)
and deterministic tool orchestration fallback when Ollama is offline or model is absent.
"""
import json
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.data.crop_catalog import VEGETABLE_CATALOG, VEGETABLE_NAMES
from app.schemas.models import AgentChatRequest, CropRecommendRequest
from app.services.crop_recommendation import recommend_crops
from app.services.irrigation_service import get_pump_status, list_irrigation_history
from app.services.mandi_service import fetch_commodities, fetch_mandi_prices
from app.services.price_analysis import predict_mandi_prices
from app.services.resource_service import get_resource_optimization
from app.services.sensor_service import get_esp32_connection_status, get_farm_profile, get_latest_sensor


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


OLLAMA_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_live_sensor_readings",
            "description": "Read latest soil moisture, DHT22 temperature, humidity, soil pH, ESP32 connection, and farm profile.",
            "parameters": {
                "type": "object",
                "properties": {"farm_id": {"type": "string", "description": "Farm identifier"}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_pump_and_irrigation_status",
            "description": "Inspect water pump ON/OFF state, Auto vs Manual mode, emergency stop lock, max runtime limit, and recent runs.",
            "parameters": {
                "type": "object",
                "properties": {"farm_id": {"type": "string"}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_live_mandi_prices",
            "description": "Fetch live wholesale vegetable market prices from api.dharun.dev for a state/district/market/commodity.",
            "parameters": {
                "type": "object",
                "properties": {
                    "commodity": {"type": "string", "description": "e.g., Tomato, Onion, Potato, Green Chilli, Cucumbar(Kheera)"},
                    "state": {"type": "string", "description": "e.g., Karnataka"},
                    "district": {"type": "string"},
                    "market": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_live_mandi_commodities",
            "description": "List all available commodities currently reported on api.dharun.dev for a given state.",
            "parameters": {
                "type": "object",
                "properties": {"state": {"type": "string"}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_crop_recommendation",
            "description": "Evaluate which vegetable to grow using ML suitability + live market prices + estimated profit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "farm_id": {"type": "string"},
                    "water_availability": {"type": "string", "enum": ["Low", "Medium", "High"]},
                    "market": {"type": "string"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_price_trend_forecast",
            "description": "Analyze up to 30-day APMC history and produce statistical trend projection (requires >=7 days).",
            "parameters": {
                "type": "object",
                "properties": {
                    "commodity": {"type": "string"},
                    "state": {"type": "string"},
                    "days": {"type": "integer"},
                },
                "required": ["commodity"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_resource_optimization_plan",
            "description": "Retrieve water consumption, irrigation timing tips, and fertilizer/NPK recommendations for the farm.",
            "parameters": {
                "type": "object",
                "properties": {"farm_id": {"type": "string"}},
                "required": [],
            },
        },
    },
]


async def _execute_tool(name: str, args: Dict[str, Any], default_farm_id: str) -> Dict[str, Any]:
    farm_id = str(args.get("farm_id") or default_farm_id)

    if name == "get_live_sensor_readings":
        farm = get_farm_profile(farm_id)
        latest = get_latest_sensor(farm_id)
        conn = get_esp32_connection_status(farm, latest)
        return {
            "farm": farm.model_dump(),
            "connection": conn,
            "latest_reading": latest.model_dump() if latest else None,
        }

    if name == "get_pump_and_irrigation_status":
        pump = get_pump_status(farm_id)
        hist = list_irrigation_history(farm_id, limit=5)
        return {
            "pump_control": pump.model_dump(),
            "recent_irrigation_runs": [h.model_dump() for h in hist],
        }

    if name == "get_live_mandi_commodities":
        state = str(args.get("state") or settings.DEFAULT_MANDI_STATE)
        res = await fetch_commodities(state=state)
        return {
            "status": res["status"],
            "is_live": res["is_live"],
            "is_cached": res["is_cached"],
            "state": res["state"],
            "total": res["total"],
            "reporting_date": res["reporting_date"],
            "top_commodities": res["data"][:15],
            "error": res.get("error"),
        }

    if name == "get_live_mandi_prices":
        res = await fetch_mandi_prices(
            commodity=args.get("commodity"),
            state=args.get("state") or settings.DEFAULT_MANDI_STATE,
            district=args.get("district"),
            market=args.get("market"),
            limit=20,
        )
        return {
            "status": res["status"],
            "is_live": res["is_live"],
            "is_cached": res["is_cached"],
            "reporting_date": res["reporting_date"],
            "retrieved_at": res["retrieved_at"],
            "total": res["total"],
            "rows": res["data"][:12],
            "error": res.get("error"),
        }

    if name == "analyze_crop_recommendation":
        req = CropRecommendRequest(
            farm_id=farm_id,
            water_availability=args.get("water_availability"),
            market=args.get("market"),
        )
        rec = await recommend_crops(req)
        return rec.model_dump()

    if name == "analyze_price_trend_forecast":
        raw_comm = str(args.get("commodity") or "Tomato")
        mapped_comm = VEGETABLE_CATALOG.get(raw_comm, {}).get("api_commodity", raw_comm)
        res = await predict_mandi_prices(
            commodity=mapped_comm,
            state=str(args.get("state") or settings.DEFAULT_MANDI_STATE),
            days=int(args.get("days") or 21),
        )
        return {
            "commodity": res["commodity"],
            "state": res["state"],
            "sufficient_history": res["sufficient_history"],
            "history_days": res["history_days"],
            "latest_modal_price": res["latest_modal_price"],
            "price_change_pct": res["price_change_pct"],
            "trend_direction": res["trend_direction"],
            "forecasts": res["forecasts"],
            "disclaimer": res["disclaimer"],
        }

    if name == "get_resource_optimization_plan":
        return get_resource_optimization(farm_id)

    return {"error": f"Unknown tool '{name}'"}


async def get_ollama_status() -> Dict[str, Any]:
    url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.json()
        models = [m.get("name", "") for m in data.get("models", []) if isinstance(m, dict)]
        return {
            "online": True,
            "base_url": settings.OLLAMA_BASE_URL,
            "configured_model": settings.OLLAMA_MODEL,
            "available_models": models,
            "active_model": settings.OLLAMA_MODEL if settings.OLLAMA_MODEL in models else (models[0] if models else None),
        }
    except Exception as exc:
        return {
            "online": False,
            "base_url": settings.OLLAMA_BASE_URL,
            "configured_model": settings.OLLAMA_MODEL,
            "available_models": [],
            "active_model": None,
            "error": f"{exc.__class__.__name__}: {exc}",
        }


def _detect_mentioned_vegetables(text: str) -> List[str]:
    low = text.lower()
    found = []
    for veg in VEGETABLE_NAMES:
        if veg.lower() in low or VEGETABLE_CATALOG[veg]["api_commodity"].lower() in low:
            found.append(veg)
    return found


async def agent_chat(req: AgentChatRequest) -> Dict[str, Any]:
    farm_id = req.farm_id
    ollama_info = await get_ollama_status()
    tool_trace: List[Dict[str, Any]] = []

    system_prompt = (
        "You are Grow Guardian, an Agricultural Agentic AI Advisor for farmers in Karnataka, India. "
        "Always inspect real sensor data and live market prices using your tools before answering. "
        "STRICT RULES: "
        "1) Clearly label whether sensor readings are SIMULATED or MEASURED (ESP32 hardware). "
        "2) Never fabricate vegetable prices — quote exact modal price (₹/qtl and ₹/kg) & market date from tools, or say unavailable. "
        "3) Distinguish historical market facts vs ML statistical forecasts with explicit disclaimers. "
        "4) Note when NPK sensor probes are absent. "
        "5) Never authorize hardware irrigation blindly; explain pump mode & threshold safety."
    )

    if ollama_info["online"] and ollama_info["active_model"]:
        model_name = ollama_info["active_model"]
        messages: List[Dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for h in req.history[-6:]:
            messages.append({"role": h.role, "content": h.content})
        messages.append({"role": "user", "content": req.message})

        try:
            async with httpx.AsyncClient(timeout=settings.OLLAMA_TIMEOUT_SECONDS) as client:
                final_text = ""
                for _ in range(4):
                    resp = await client.post(
                        f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat",
                        json={
                            "model": model_name,
                            "messages": messages,
                            "tools": OLLAMA_TOOLS,
                            "stream": False,
                        },
                    )
                    resp.raise_for_status()
                    payload = resp.json()
                    msg = payload.get("message") or {}
                    tool_calls = msg.get("tool_calls") or []
                    messages.append(msg)

                    if not tool_calls:
                        final_text = msg.get("content", "").strip()
                        break

                    for tc in tool_calls:
                        fn = tc.get("function") or {}
                        fn_name = str(fn.get("name", ""))
                        raw_args = fn.get("arguments") or {}
                        if isinstance(raw_args, str):
                            try:
                                raw_args = json.loads(raw_args)
                            except Exception:
                                raw_args = {}
                        result = await _execute_tool(fn_name, raw_args, farm_id)
                        tool_trace.append({"tool": fn_name, "arguments": raw_args})
                        messages.append(
                            {
                                "role": "tool",
                                "name": fn_name,
                                "content": json.dumps(result, default=str)[:4500],
                            }
                        )

                if final_text:
                    now_iso = _now_iso()
                    rtdb.push(
                        f"ai_decisions/{farm_id}",
                        {
                            "decision_type": "agent_chat",
                            "prompt": req.message,
                            "tools_used": [t["tool"] for t in tool_trace],
                            "ollama_used": True,
                            "model": model_name,
                            "explanation": final_text[:500],
                            "created_at": now_iso,
                        },
                    )
                    return {
                        "reply": final_text,
                        "ollama_used": True,
                        "ollama_status": ollama_info,
                        "tools_executed": tool_trace,
                        "created_at": now_iso,
                    }
        except Exception as exc:
            ollama_info["fallback_reason"] = f"Ollama call error: {exc.__class__.__name__}: {exc}"

    low = req.message.lower()
    mentioned = _detect_mentioned_vegetables(req.message)

    sensor_bundle = await _execute_tool("get_live_sensor_readings", {}, farm_id)
    tool_trace.append({"tool": "get_live_sensor_readings", "arguments": {"farm_id": farm_id}})

    pump_bundle = await _execute_tool("get_pump_and_irrigation_status", {}, farm_id)
    tool_trace.append({"tool": "get_pump_and_irrigation_status", "arguments": {"farm_id": farm_id}})

    sections: List[str] = []
    farm_d = sensor_bundle["farm"]
    reading = sensor_bundle["latest_reading"]
    conn = sensor_bundle["connection"]
    pump_d = pump_bundle["pump_control"]

    if reading:
        src_tag = "SIMULATED" if reading["data_type"] == "simulated" else "MEASURED (ESP32)"
        sections.append(
            f"**Field Telemetry [{src_tag} — {conn['status_label']}]:** "
            f"Soil Moisture **{reading['soil_moisture']}%** (threshold {farm_d['moistureMinThreshold']}%, target {farm_d['moistureTarget']}%), "
            f"DHT22 Temp **{reading['temperature']}°C**, Humidity **{reading['humidity']}%**, Soil pH **{reading['soil_ph']}**. "
            f"Active crop: **{farm_d['currentCrop']}** ({farm_d['location']})."
        )
    else:
        sections.append("**Field Telemetry:** No recent sensor telemetry available.")

    if any(k in low for k in ["irrigat", "pump", "water", "moisture", "dry", "wet", "sprink", "fertil", "resource", "save"]):
        res_plan = await _execute_tool("get_resource_optimization_plan", {}, farm_id)
        tool_trace.append({"tool": "get_resource_optimization_plan", "arguments": {"farm_id": farm_id}})
        wm = res_plan["water_metrics"]
        sections.append(
            f"**Irrigation & Pump Safety:** Pump is **{'ON' if pump_d['pumpOn'] else 'OFF'}** in **{pump_d['mode']}** mode "
            f"(Emergency STOP: {'ACTIVE' if pump_d['emergencyStop'] else 'Clear'}, Max Runtime Guard: {pump_d['maxRuntimeMinutes']} min). "
            f"Reason: *{pump_d['lastReason']}*. Logged consumption: **{wm['total_water_liters']} L** over {wm['total_irrigation_runs']} runs "
            f"(~{wm['estimated_water_saved_liters']} L est. saved vs fixed flood timing)."
        )
        if res_plan["savings_tips"]:
            sections.append("**Actionable Resource Tips:**\n" + "\n".join(f"- [{t['category']}] {t['tip']}" for t in res_plan["savings_tips"]))

    ask_crop = any(k in low for k in ["grow", "crop", "plant", "recommend", "profit", "best", "vegetable", "harvest", "cultivat"])
    ask_price = any(k in low for k in ["price", "mandi", "market", "rate", "cost", "sell", "trend", "forecast", "quintal"]) or bool(mentioned)

    if ask_crop:
        rec_d = await _execute_tool("analyze_crop_recommendation", {"market": farm_d["preferredMarket"]}, farm_id)
        tool_trace.append({"tool": "analyze_crop_recommendation", "arguments": {"farm_id": farm_id}})
        best = rec_d["best_recommendation"]
        alts = ", ".join(f"{a['vegetable']} (Score {a['combined_score']}, {a['soil_suitability']}% soil)" for a in rec_d["alternatives"])
        price_str = (
            f"₹{best['current_modal_price_quintal']:,.0f}/qtl (₹{best['price_per_kg']}/kg at {best['market_name']}, {best['price_date']} [{best['price_status']}])"
            if best.get("current_modal_price_quintal")
            else "unavailable from api.dharun.dev"
        )
        profit_str = f"₹{best['estimated_profit_inr']:,.0f}" if best.get("estimated_profit_inr") is not None else "unavailable (no live price)"
        sections.append(
            f"**AI Crop Advisor Recommendation ({rec_d['location']}):**\n"
            f"- **Top Choice:** **{best['vegetable']}** (Combined Score: **{best['combined_score']}**, Soil Suitability: **{best['soil_suitability']}%**, Water Need: {best['water_requirement']})\n"
            f"- **Market Rate:** {price_str}\n"
            f"- **Estimated Economics ({farm_d['areaHectares']} ha):** Expected Yield {best['expected_yield_quintals']} qtl | Est. Cost ₹{best['estimated_cultivation_cost_inr']:,.0f} | Est. Net Profit {profit_str}\n"
            f"- **Alternatives:** {alts}\n"
            f"- *Note:* {rec_d['nutrient_data_note']}"
        )
    elif ask_price:
        target_veg = mentioned[0] if mentioned else farm_d["currentCrop"]
        api_comm = VEGETABLE_CATALOG.get(target_veg, {}).get("api_commodity", target_veg)
        mkt_d = await _execute_tool("get_live_mandi_prices", {"commodity": api_comm, "state": farm_d["state"]}, farm_id)
        tool_trace.append({"tool": "get_live_mandi_prices", "arguments": {"commodity": api_comm, "state": farm_d["state"]}})

        if mkt_d["rows"]:
            top_rows = mkt_d["rows"][:4]
            bullets = "\n".join(
                f"  - {r['market']} ({r['district']}): ₹{r['modal_price']:,.0f}/qtl (₹{r['price_per_kg']}/kg), variety *{r['variety']}*, date {r['date']}"
                for r in top_rows
                if r.get("modal_price") is not None
            )
            tag = "LIVE API" if mkt_d["is_live"] else "CACHED SNAPSHOT"
            sections.append(f"**Mandi Prices for {api_comm} ({farm_d['state']}) [{tag}]:**\n{bullets}")
        else:
            sections.append(f"**Mandi Prices for {api_comm}:** Unavailable ({mkt_d.get('error') or 'no rows returned'}).")

        if any(k in low for k in ["trend", "forecast", "predict", "future", "history"]):
            pred_d = await _execute_tool("analyze_price_trend_forecast", {"commodity": api_comm, "state": farm_d["state"], "days": 21}, farm_id)
            tool_trace.append({"tool": "analyze_price_trend_forecast", "arguments": {"commodity": api_comm}})
            if pred_d["sufficient_history"] and pred_d["forecasts"]:
                f_str = " | ".join(
                    f"+{f['horizon_days']}d: est. ₹{f['estimated_modal_price']:,.0f}/qtl (₹{f['estimated_price_per_kg']}/kg)"
                    for f in pred_d["forecasts"]
                )
                sections.append(
                    f"**Price Trend ({pred_d['history_days']} reporting days):** Direction **{pred_d['trend_direction']}** "
                    f"({pred_d['price_change_pct']}%). Forecast: {f_str}.\n*{pred_d['disclaimer']}*"
                )
            else:
                sections.append(f"**Price Trend Note:** {pred_d['disclaimer']}")

    if len(sections) <= 1:
        rec_d = await _execute_tool("analyze_crop_recommendation", {"market": farm_d["preferredMarket"]}, farm_id)
        tool_trace.append({"tool": "analyze_crop_recommendation", "arguments": {"farm_id": farm_id}})
        best = rec_d["best_recommendation"]
        sections.append(
            f"**Pump State:** **{'ON' if pump_d['pumpOn'] else 'OFF'}** ({pump_d['mode']} mode). "
            f"**Best Crop Option Right Now:** **{best['vegetable']}** ({best['soil_suitability']}% soil fit"
            + (f", ₹{best['current_modal_price_quintal']:,.0f}/qtl at {best['market_name']}" if best.get("current_modal_price_quintal") else ", live price unavailable")
            + "). Ask about specific vegetables, irrigation schedules, NPK/fertilizer dosage, or Karnataka market comparisons!"
        )

    sections.append(
        "*Runtime Note: Structured backend tool pipeline executed directly (Ollama local LLM offline at "
        f"`{settings.OLLAMA_BASE_URL}`). Start Ollama with `ollama run {settings.OLLAMA_MODEL}` to enable conversational LLM synthesis.*"
    )

    reply_text = "\n\n".join(sections)
    now_iso = _now_iso()
    rtdb.push(
        f"ai_decisions/{farm_id}",
        {
            "decision_type": "agent_chat",
            "prompt": req.message,
            "tools_used": [t["tool"] for t in tool_trace],
            "ollama_used": False,
            "model": "deterministic_tool_orchestrator",
            "explanation": reply_text[:500],
            "created_at": now_iso,
        },
    )
    return {
        "reply": reply_text,
        "ollama_used": False,
        "ollama_status": ollama_info,
        "tools_executed": tool_trace,
        "created_at": now_iso,
    }


def list_ai_decisions(farm_id: str = "farm-mandya-01", limit: int = 30) -> List[Dict[str, Any]]:
    raw = rtdb.get(f"ai_decisions/{farm_id}") or {}
    if not isinstance(raw, dict):
        return []
    out: List[Dict[str, Any]] = []
    for k, v in raw.items():
        if isinstance(v, dict):
            v.setdefault("id", k)
            out.append(v)
    out.sort(key=lambda d: d.get("created_at", ""), reverse=True)
    return out[:limit]

"""
Ollama Local LLM Agentic Assistant Service.
Provides structured backend tools so the LLM NEVER invents sensor readings or market prices.
When Ollama is unavailable locally, explicitly reports Ollama status and executes the exact
same structured backend tools to return transparent, grounded answers.
"""
import json
from typing import Any, Dict, List, Tuple

import httpx

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.ml.price_predictor import predict_vegetable_prices
from app.schemas.models import AssistantChatRequest, CropSelectionRequest
from app.services.alert_service import list_alerts
from app.services.crop_agent_service import run_agentic_crop_selection
from app.services.iot_service import get_farm_profile, get_latest_sensor, get_sensor_connection_status
from app.services.market_service import get_historical_price_analytics, get_market_prices
from app.services.pump_service import get_pump_state
from app.services.resource_service import get_resource_optimization_report


ASSISTANT_SYSTEM_PROMPT = (
    "You are Grow Guardian, an expert Agricultural Agentic AI assistant. "
    "You MUST use the provided structured tools to read actual sensor readings, pump states, "
    "Karnataka vegetable market prices, ML price predictions, crop suitability & profit analyses, "
    "and resource reports. NEVER fabricate sensor measurements or market prices. "
    "Clearly label ML/profit predictions as estimates, and distinguish live vs cached market data."
)

OLLAMA_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_live_farm_sensors_and_pump",
            "description": "Retrieve latest farm sensor readings (soil moisture, temperature, humidity, pH), ESP32 connection status, and water pump Auto/Manual status.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_karnataka_vegetable_prices",
            "description": "Retrieve current/cached Karnataka APMC vegetable market prices (min, max, modal per quintal, market name, updated date, is_live flag).",
            "parameters": {
                "type": "object",
                "properties": {
                    "vegetable": {"type": "string", "description": "Optional vegetable filter, e.g. Tomato, Onion, Beans, Capsicum"},
                    "market": {"type": "string", "description": "Optional Karnataka market name, e.g. Mandya, Bengaluru, Mysuru, Kolar"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_price_trend_and_forecast",
            "description": "Get historical price trend and Scikit-learn 7/15/30-day estimated price prediction for a vegetable.",
            "parameters": {
                "type": "object",
                "properties": {
                    "vegetable": {"type": "string", "description": "Vegetable name e.g. Tomato"},
                },
                "required": ["vegetable"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_best_vegetable_crop",
            "description": "Run Agentic AI Crop Selection combining agricultural soil/climate suitability, water availability, market prices, cultivation cost, yield, and estimated profit.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_resource_and_water_optimization",
            "description": "Get water consumption, irrigation frequency, pump runtime, estimated NPK fertilizer needs, and water/fertilizer waste-reduction advice.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


async def check_ollama_status() -> Tuple[bool, str]:
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            if resp.status_code == 200:
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                return True, f"online ({', '.join(models[:4]) or 'no models pulled'})"
            return False, f"HTTP {resp.status_code}"
    except Exception as exc:
        return False, f"offline ({exc.__class__.__name__})"


async def execute_assistant_tool(tool_name: str, args: Dict[str, Any], farm_id: str) -> Dict[str, Any]:
    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)

    if tool_name == "get_live_farm_sensors_and_pump":
        pump = get_pump_state(farm_id)
        conn = get_sensor_connection_status(farm, latest)
        alerts = list_alerts(farm_id, include_acknowledged=False)
        return {
            "farm_name": farm.farm_name,
            "location": farm.location,
            "current_crop": farm.current_crop,
            "moisture_min_threshold": farm.moisture_min_threshold,
            "moisture_target": farm.moisture_target,
            "sensor": latest.model_dump() if latest else None,
            "connection_status": conn,
            "pump": pump.model_dump(),
            "active_alerts": [a.model_dump() for a in alerts[:5]],
        }

    if tool_name == "get_karnataka_vegetable_prices":
        veg = args.get("vegetable")
        mkt = args.get("market") or farm.preferred_market
        res = await get_market_prices(state=farm.state, market=mkt, vegetable=veg)
        return res

    if tool_name == "get_price_trend_and_forecast":
        veg = str(args.get("vegetable") or farm.current_crop or "Tomato")
        pred = predict_vegetable_prices(veg, market=farm.preferred_market, persist_to_firebase=False)
        analytics = get_historical_price_analytics(vegetable=veg, market=farm.preferred_market)
        return {
            "prediction": pred.model_dump(),
            "highest_priced": analytics.get("highest_priced"),
            "lowest_priced": analytics.get("lowest_priced"),
            "comparison": analytics.get("comparison"),
        }

    if tool_name == "recommend_best_vegetable_crop":
        rec = await run_agentic_crop_selection(CropSelectionRequest(farm_id=farm_id))
        return rec.model_dump()

    if tool_name == "get_resource_and_water_optimization":
        return get_resource_optimization_report(farm_id)

    return {"error": f"Unknown tool '{tool_name}'"}


async def handle_assistant_chat(req: AssistantChatRequest) -> Dict[str, Any]:
    is_online, status_detail = await check_ollama_status()
    traces: List[Dict[str, Any]] = []
    tool_outputs: Dict[str, Any] = {}

    if is_online:
        convo: List[Dict[str, Any]] = [{"role": "system", "content": ASSISTANT_SYSTEM_PROMPT}]
        for turn in req.history[-8:]:
            convo.append({"role": turn.role, "content": turn.content})
        convo.append({"role": "user", "content": f"[Farm ID: {req.farm_id}] {req.message}"})

        try:
            async with httpx.AsyncClient(timeout=float(settings.OLLAMA_TIMEOUT_SECONDS)) as client:
                for _ in range(5):
                    resp = await client.post(
                        f"{settings.OLLAMA_BASE_URL}/api/chat",
                        json={
                            "model": settings.OLLAMA_MODEL,
                            "messages": convo,
                            "tools": OLLAMA_TOOLS,
                            "stream": False,
                        },
                    )
                    resp.raise_for_status()
                    msg = resp.json().get("message", {})
                    convo.append(msg)
                    calls = msg.get("tool_calls") or []
                    if not calls:
                        text = (msg.get("content") or "").strip()
                        if text:
                            return {
                                "reply": text,
                                "ollama_used": True,
                                "ollama_status": status_detail,
                                "model": settings.OLLAMA_MODEL,
                                "tools_invoked": traces,
                            }
                        break

                    for tc in calls:
                        fn = tc.get("function", {})
                        t_name = fn.get("name", "")
                        t_args = fn.get("arguments") or {}
                        if isinstance(t_args, str):
                            try:
                                t_args = json.loads(t_args)
                            except Exception:
                                t_args = {}
                        t_res = await execute_assistant_tool(t_name, t_args, req.farm_id)
                        tool_outputs[t_name] = t_res
                        traces.append({"tool_name": t_name, "arguments": t_args, "result": t_res})
                        convo.append({"role": "tool", "content": json.dumps(t_res)})
        except Exception as exc:
            status_detail = f"ollama-fallback ({exc.__class__.__name__})"

    # Grounded deterministic tool routing when Ollama is offline or didn't emit final answer
    sensors_pump = await execute_assistant_tool("get_live_farm_sensors_and_pump", {}, req.farm_id)
    traces.append({"tool_name": "get_live_farm_sensors_and_pump", "arguments": {}, "result": sensors_pump})

    q = req.message.lower()
    reply_lines = [f"[Ollama status: {status_detail} — responding strictly from verified Grow Guardian tools]\n"]

    if any(w in q for w in ["price", "tomato", "onion", "highest", "market", "trend", "cost"]):
        mkt = await execute_assistant_tool("get_karnataka_vegetable_prices", {}, req.farm_id)
        traces.append({"tool_name": "get_karnataka_vegetable_prices", "arguments": {}, "result": mkt})
        analytics = get_historical_price_analytics(market=mkt.get("selected_market", "Mandya"))
        prices = mkt.get("prices", [])
        source_tag = "Live Agmarknet" if mkt.get("is_live") else f"Reference/Cached ({mkt.get('last_updated_date')})"

        matched = [p for p in prices if p["vegetable"].lower() in q]
        if matched:
            for p in matched[:3]:
                pred = predict_vegetable_prices(p["vegetable"], market=p["market_name"], persist_to_firebase=False)
                fc_30 = pred.horizons[-1] if pred.horizons else None
                reply_lines.append(
                    f"• {p['vegetable']} in {p['market_name']} ({source_tag}): Modal ₹{p['modal_price_quintal']:,.0f}/quintal "
                    f"(Min ₹{p['min_price_quintal']:,.0f} – Max ₹{p['max_price_quintal']:,.0f})."
                    + (f" 30-day ML estimate: ₹{fc_30.predicted_modal_price:,.0f}/qtl ({fc_30.pct_change_from_latest:+.1f}%)." if fc_30 else "")
                )
        else:
            hi = analytics.get("highest_priced")
            lo = analytics.get("lowest_priced")
            if hi and lo:
                reply_lines.append(
                    f"• Market Snapshot ({mkt.get('selected_market')}, {source_tag}): "
                    f"Highest priced is **{hi['vegetable']}** at ₹{hi['latest_modal_price']:,.0f}/qtl; "
                    f"lowest is **{lo['vegetable']}** at ₹{lo['latest_modal_price']:,.0f}/qtl."
                )
            increasing = [c for c in analytics.get("comparison", []) if c["direction"] == "increasing"]
            if increasing:
                increasing.sort(key=lambda x: x["pct_change"], reverse=True)
                top_inc = ", ".join(f"{c['vegetable']} ({c['pct_change']:+.1f}%)" for c in increasing[:3])
                reply_lines.append(f"• Strongest upward price trends: {top_inc}.")

    if any(w in q for w in ["grow", "crop", "vegetable", "suitable", "soil", "profit", "recommend"]):
        crop_rec = await execute_assistant_tool("recommend_best_vegetable_crop", {}, req.farm_id)
        traces.append({"tool_name": "recommend_best_vegetable_crop", "arguments": {}, "result": crop_rec})
        best = crop_rec["best_vegetable"]
        alts = ", ".join(f"{a['vegetable']} ({a['agricultural_suitability_score']}% fit)" for a in crop_rec["alternatives"])
        reply_lines.append(
            f"• Best Vegetable Recommendation: **{best['vegetable']}** "
            f"(Suitability {best['agricultural_suitability_score']}%, Market Price ₹{best['current_modal_price_quintal']:,.0f}/qtl, "
            f"Est. Profit ₹{best['estimated_profit_inr']:,.0f} over {best['estimated_harvest_days']} days).\n"
            f"• Alternatives: {alts}.\n"
            f"• Reasoning: {best['explanation']}"
        )

    if any(w in q for w in ["moisture", "irrigat", "pump", "water", "reduce", "fertilizer", "resource"]):
        res = await execute_assistant_tool("get_resource_and_water_optimization", {}, req.farm_id)
        traces.append({"tool_name": "get_resource_and_water_optimization", "arguments": {}, "result": res})
        s = sensors_pump.get("sensor") or {}
        p = sensors_pump.get("pump") or {}
        m_val = s.get("soil_moisture", "N/A")
        m_min = sensors_pump.get("moisture_min_threshold", 38)
        m_tgt = sensors_pump.get("moisture_target", 62)
        irr_advice = (
            f"Moisture ({m_val}%) is below threshold ({m_min}%): turn ON irrigation until target {m_tgt}%."
            if isinstance(m_val, (int, float)) and m_val < m_min
            else f"Moisture ({m_val}%) is safe above threshold ({m_min}%): keep pump OFF to conserve water."
        )
        reply_lines.append(
            f"• Sensor & Pump ({s.get('data_type', 'telemetry')}): Moisture {m_val}%, Temp {s.get('temperature', 'N/A')}°C, "
            f"pH {s.get('soil_ph', 'N/A')} | Pump: {'ON' if p.get('pump_on') else 'OFF'} ({p.get('mode', 'auto')} mode).\n"
            f"• Irrigation Advice: {irr_advice}\n"
            f"• Resource Optimization: {'; '.join(res.get('ai_suggestions', []))}"
        )

    if len(reply_lines) == 1:
        s = sensors_pump.get("sensor") or {}
        p = sensors_pump.get("pump") or {}
        reply_lines.append(
            f"• Current Farm Status ({sensors_pump.get('farm_name')}): Crop={sensors_pump.get('current_crop')}, "
            f"Soil Moisture={s.get('soil_moisture', 'N/A')}%, Temp={s.get('temperature', 'N/A')}°C, pH={s.get('soil_ph', 'N/A')}, "
            f"Pump={'ON' if p.get('pump_on') else 'OFF'} ({p.get('mode')} mode). Ask me about crops, today's Karnataka prices, or irrigation!"
        )

    return {
        "reply": "\n".join(reply_lines),
        "ollama_used": False,
        "ollama_status": status_detail,
        "model": "structured-tool-diagnostics",
        "tools_invoked": traces,
    }

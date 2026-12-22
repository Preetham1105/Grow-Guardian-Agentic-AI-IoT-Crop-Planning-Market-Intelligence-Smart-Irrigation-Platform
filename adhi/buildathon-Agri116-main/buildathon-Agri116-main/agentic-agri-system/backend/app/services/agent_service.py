"""
Agentic AI Service powered by local Ollama tool-calling (/api/chat) with
explicit status reporting and structured agricultural tool execution.
"""
import json
from typing import Any, Dict, List, Tuple

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import AgentDecision, Farm
from app.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    AgentEvaluateResponse,
    AgentToolCallTrace,
)
from app.services.agent_tools import OLLAMA_TOOL_SCHEMAS, execute_agent_tool


SYSTEM_PROMPT = (
    "You are an autonomous sustainable agriculture AI agent managing a precision IoT farm. "
    "ALWAYS call the provided tools to inspect live sensor readings, weather, anomalies, "
    "ML crop recommendations, irrigation plans, and fertilizer deficits before answering. "
    "Clearly distinguish measured/simulated sensor metrics from estimated recommendations. "
    "NEVER claim a physical water pump was started automatically — pump actuation requires "
    "explicit human safety authorization in the Smart Irrigation page."
)


async def check_ollama_health() -> Tuple[bool, str]:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{settings.OLLAMA_BASE_URL}/api/tags")
            if resp.status_code == 200:
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                return True, f"online (models: {', '.join(models[:4]) or 'none loaded'})"
            return False, f"unreachable (HTTP {resp.status_code})"
    except Exception as exc:
        return False, f"offline ({exc.__class__.__name__})"


async def _run_ollama_tool_loop(
    messages: List[Dict[str, Any]],
    db: Session,
    farm: Farm,
) -> Tuple[bool, str, str, List[AgentToolCallTrace], Dict[str, Any]]:
    """
    Execute multi-turn tool-calling conversation against Ollama /api/chat.
    Returns (ollama_used, ollama_status, final_text, tool_traces, raw_outputs_by_tool).
    """
    traces: List[AgentToolCallTrace] = []
    raw_outputs: Dict[str, Any] = {}

    is_up, health_status = await check_ollama_health()
    if not is_up:
        return False, health_status, "", traces, raw_outputs

    convo = [{"role": "system", "content": SYSTEM_PROMPT}, *messages]

    try:
        async with httpx.AsyncClient(timeout=float(settings.OLLAMA_TIMEOUT_SECONDS)) as client:
            for _ in range(6):
                payload = {
                    "model": settings.OLLAMA_MODEL,
                    "messages": convo,
                    "tools": OLLAMA_TOOL_SCHEMAS,
                    "stream": False,
                }
                resp = await client.post(f"{settings.OLLAMA_BASE_URL}/api/chat", json=payload)
                resp.raise_for_status()
                data = resp.json()
                msg = data.get("message", {})
                convo.append(msg)

                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    content = (msg.get("content") or "").strip()
                    if content:
                        return True, health_status, content, traces, raw_outputs
                    break

                for tc in tool_calls:
                    fn = tc.get("function", {})
                    tool_name = fn.get("name", "")
                    raw_args = fn.get("arguments") or {}
                    if isinstance(raw_args, str):
                        try:
                            raw_args = json.loads(raw_args)
                        except json.JSONDecodeError:
                            raw_args = {}

                    result = await execute_agent_tool(tool_name, raw_args, db, farm)
                    raw_outputs[tool_name] = result
                    traces.append(
                        AgentToolCallTrace(
                            tool_name=tool_name,
                            arguments=raw_args,
                            result_summary=result,
                        )
                    )
                    convo.append(
                        {
                            "role": "tool",
                            "content": json.dumps(result),
                        }
                    )
    except Exception as exc:
        return False, f"ollama-error ({exc.__class__.__name__})", "", traces, raw_outputs

    return False, "incomplete-response", "", traces, raw_outputs


async def _run_structured_diagnostic_pipeline(
    db: Session, farm: Farm
) -> Tuple[List[AgentToolCallTrace], Dict[str, Any]]:
    """Run all core structured agricultural tools in deterministic order."""
    tool_names = [
        "get_latest_sensor_readings",
        "get_weather_forecast",
        "evaluate_soil_and_anomalies",
        "recommend_suitable_crops",
        "analyze_water_and_irrigation_plan",
        "analyze_fertilizer_and_resources",
    ]
    traces: List[AgentToolCallTrace] = []
    outputs: Dict[str, Any] = {}
    for name in tool_names:
        res = await execute_agent_tool(name, {}, db, farm)
        outputs[name] = res
        traces.append(AgentToolCallTrace(tool_name=name, arguments={}, result_summary=res))
    return traces, outputs


def _compose_structured_summary(outputs: Dict[str, Any], ollama_status: str) -> str:
    sensors = outputs.get("get_latest_sensor_readings", {})
    weather = outputs.get("get_weather_forecast", {})
    anomalies = outputs.get("evaluate_soil_and_anomalies", {})
    crop = outputs.get("recommend_suitable_crops", {})
    irrigation = outputs.get("analyze_water_and_irrigation_plan", {})
    fert = outputs.get("analyze_fertilizer_and_resources", {})

    lines = [
        f"[Deterministic Tool Pipeline | Ollama status: {ollama_status}]",
        (
            f"• Telemetry ({sensors.get('data_type', 'unknown')}): Soil moisture {sensors.get('soil_moisture_pct', 'N/A')}%, "
            f"Temp {sensors.get('temperature_c', 'N/A')}°C, Humidity {sensors.get('humidity_pct', 'N/A')}%, "
            f"pH {sensors.get('soil_ph', 'N/A')}, Tank {sensors.get('water_available_liters', 'N/A')} L."
        ),
        (
            f"• Weather ({weather.get('provider', 'n/a')}): {weather.get('condition', 'N/A')} at {weather.get('temperature_c', 'N/A')}°C. "
            f"{weather.get('irrigation_advisory', '')}"
        ),
        (
            f"• ML Crop Fit (estimated): Top match '{crop.get('recommended_crop', 'N/A')}' "
            f"({crop.get('confidence_score', 0)}% confidence)."
        ),
        (
            f"• Irrigation Plan (estimated): Needed={irrigation.get('irrigation_needed')}, "
            f"Duration={irrigation.get('recommended_irrigation_minutes', irrigation.get('recommended_duration_minutes', 0))} min, "
            f"Volume={irrigation.get('estimated_water_liters', 0)} L. {irrigation.get('reason', '')}"
        ),
        (
            f"• Fertilizer & Wastage (estimated): Deficiencies={fert.get('deficient_nutrients') or 'None'}. "
            f"Est. wastage cut: {fert.get('estimated_wastage_reduction_pct', 0)}%."
        ),
        f"• Anomalies/Alerts: {anomalies.get('active_alerts_count', 0)} active alert(s).",
    ]
    return "\n".join(lines)


async def evaluate_farm_with_agent(
    db: Session,
    farm: Farm,
    trigger_mode: str = "manual_evaluate",
) -> AgentEvaluateResponse:
    prompt = (
        f"Perform a full autonomous evaluation for farm '{farm.name}' (crop: {farm.current_crop}). "
        "Call all diagnostic tools: latest sensors, weather forecast, anomalies, ML crop recommendation, "
        "irrigation plan, and fertilizer optimization. Provide a concise actionable farm briefing."
    )
    ollama_used, ollama_status, llm_reply, traces, outputs = await _run_ollama_tool_loop(
        [{"role": "user", "content": prompt}], db, farm
    )

    # Ensure every required structured tool was executed so DB decision fields stay complete
    required_tools = [
        "get_latest_sensor_readings",
        "get_weather_forecast",
        "evaluate_soil_and_anomalies",
        "recommend_suitable_crops",
        "analyze_water_and_irrigation_plan",
        "analyze_fertilizer_and_resources",
    ]
    for name in required_tools:
        if name not in outputs:
            res = await execute_agent_tool(name, {}, db, farm)
            outputs[name] = res
            traces.append(AgentToolCallTrace(tool_name=name, arguments={}, result_summary=res))

    anomalies = outputs["evaluate_soil_and_anomalies"]
    crop = outputs["recommend_suitable_crops"]
    irrigation = outputs["analyze_water_and_irrigation_plan"]
    fert = outputs["analyze_fertilizer_and_resources"]

    deficient = fert.get("deficient_nutrients") or []
    fert_action = (
        f"Apply targeted {', '.join(deficient)} supplements ({fert.get('estimated_wastage_reduction_pct', 0)}% wastage reduction plan)."
        if deficient
        else "NPK balanced — skip chemical application to eliminate excess fertilizer wastage."
    )

    reasoning = llm_reply if (ollama_used and llm_reply) else _compose_structured_summary(outputs, ollama_status)

    decision = AgentDecision(
        farm_id=farm.id,
        trigger_mode=trigger_mode,
        ollama_used=ollama_used,
        llm_model=settings.OLLAMA_MODEL if ollama_used else "structured-tool-pipeline",
        tools_invoked_json=[t.model_dump() for t in traces],
        anomaly_detected=bool(anomalies.get("anomaly_detected", False)),
        recommended_crop=crop.get("recommended_crop"),
        irrigation_needed=bool(irrigation.get("irrigation_needed", False)),
        recommended_irrigation_minutes=int(irrigation.get("recommended_duration_minutes", 0)),
        estimated_water_liters=float(irrigation.get("estimated_water_liters", 0.0)),
        fertilizer_action=fert_action,
        summary_reasoning=reasoning,
        raw_tool_outputs_json=outputs,
    )
    db.add(decision)
    db.commit()
    db.refresh(decision)

    return AgentEvaluateResponse(
        decision_id=decision.id,
        farm_id=farm.id,
        ollama_used=decision.ollama_used,
        ollama_status=ollama_status,
        llm_model=decision.llm_model,
        tools_invoked=traces,
        anomaly_detected=decision.anomaly_detected,
        recommended_crop=decision.recommended_crop,
        irrigation_needed=decision.irrigation_needed,
        recommended_irrigation_minutes=decision.recommended_irrigation_minutes,
        estimated_water_liters=decision.estimated_water_liters,
        fertilizer_action=decision.fertilizer_action,
        summary_reasoning=decision.summary_reasoning,
        safety_note="Pump remains locked until authorized manually via Smart Irrigation safety interlock.",
        created_at=decision.created_at,
    )


async def answer_farmer_chat(
    db: Session,
    farm: Farm,
    req: AgentChatRequest,
) -> AgentChatResponse:
    history_msgs = [{"role": m.role, "content": m.content} for m in req.history[-8:]]
    history_msgs.append({"role": "user", "content": req.message})

    ollama_used, ollama_status, llm_reply, traces, outputs = await _run_ollama_tool_loop(
        history_msgs, db, farm
    )

    if not outputs:
        traces, outputs = await _run_structured_diagnostic_pipeline(db, farm)
    elif "get_latest_sensor_readings" not in outputs:
        res = await execute_agent_tool("get_latest_sensor_readings", {}, db, farm)
        outputs["get_latest_sensor_readings"] = res
        traces.append(AgentToolCallTrace(tool_name="get_latest_sensor_readings", arguments={}, result_summary=res))

    if ollama_used and llm_reply:
        reply = llm_reply
    else:
        # Grounded tool-based response clearly indicating Ollama is offline (never faked as LLM output)
        reply = _build_grounded_tool_chat_reply(req.message, outputs, ollama_status)

    snapshot = {
        "sensors": outputs.get("get_latest_sensor_readings", {}),
        "irrigation": outputs.get("analyze_water_and_irrigation_plan", {}),
        "crop": outputs.get("recommend_suitable_crops", {}),
    }

    return AgentChatResponse(
        reply=reply,
        ollama_used=ollama_used,
        ollama_status=ollama_status,
        llm_model=settings.OLLAMA_MODEL if ollama_used else "structured-tool-diagnostics",
        tools_invoked=traces,
        farm_context_snapshot=snapshot,
    )


def _build_grounded_tool_chat_reply(
    question: str,
    outputs: Dict[str, Any],
    ollama_status: str,
) -> str:
    q = question.lower()
    sensors = outputs.get("get_latest_sensor_readings", {})
    irrigation = outputs.get("analyze_water_and_irrigation_plan", {})
    crop = outputs.get("recommend_suitable_crops", {})
    fert = outputs.get("analyze_fertilizer_and_resources", {})
    weather = outputs.get("get_weather_forecast", {})
    anomalies = outputs.get("evaluate_soil_and_anomalies", {})

    header = f"Ollama local LLM is currently {ollama_status}. Answering directly from live structured farm tools:\n\n"

    if any(w in q for w in ["crop", "plant", "suitable", "grow"]):
        alts = ", ".join(f"{a['crop']} ({a['confidence']}%)" for a in crop.get("alternatives", []))
        return (
            header
            + f"Recommended Crop (ML Estimate): **{crop.get('recommended_crop', 'N/A')}** "
            + f"({crop.get('confidence_score', 0)}% confidence).\n"
            + f"Alternatives: {alts or 'None'}.\n"
            + f"Reasoning: {crop.get('explanation', '')}"
        )

    if any(w in q for w in ["irrigat", "water", "pump", "moisture", "dry"]):
        return (
            header
            + f"Measured/Simulated Soil Moisture: **{sensors.get('soil_moisture_pct', 'N/A')}%** "
            + f"(Threshold: {irrigation.get('moisture_min_threshold', 35)}%, Target: {irrigation.get('moisture_target', 60)}%).\n"
            + f"Irrigation Needed: **{'Yes' if irrigation.get('irrigation_needed') else 'No'}** "
            + f"(Recommended: {irrigation.get('recommended_duration_minutes', 0)} min, "
            + f"Est. {irrigation.get('estimated_water_liters', 0)} L).\n"
            + f"Weather Advisory: {weather.get('irrigation_advisory', 'N/A')}\n"
            + f"Plan Details: {irrigation.get('reason', '')}\n"
            + "Tip to reduce water use: irrigate only below moisture threshold, enable rain-delay holds, and run early-morning drip cycles."
        )

    if any(w in q for w in ["fertil", "nutrient", "npk", "nitrogen", "phosphorus", "potassium", "ph"]):
        recs = fert.get("recommendations", [])
        rec_lines = (
            "\n".join(
                f"- {r['nutrient']}: {r['product_suggestion']} ({r['dosage_kg_per_hectare']} kg/ha, total {r['total_farm_kg']} kg) | Organic: {r['organic_alternative']}"
                for r in recs
            )
            if recs
            else "- No chemical deficit detected; primary NPK nutrients are balanced."
        )
        return (
            header
            + f"Current Soil NPK ({sensors.get('data_type', 'telemetry')}): "
            + f"N={sensors.get('nitrogen_mg_kg')} / P={sensors.get('phosphorus_mg_kg')} / K={sensors.get('potassium_mg_kg')} mg/kg (pH {sensors.get('soil_ph')}).\n"
            + f"Fertilizer Recommendations (Estimated):\n{rec_lines}\n"
            + f"Wastage Reduction: Est. {fert.get('estimated_wastage_reduction_pct', 0)}% savings."
        )

    if any(w in q for w in ["alert", "problem", "anomal", "issue", "status", "health"]):
        alerts_list = anomalies.get("alerts", [])
        alert_str = (
            "\n".join(f"- [{a['severity'].upper()}] {a['title']}: {a['message']}" for a in alerts_list)
            if alerts_list
            else "- Zero active alerts. Field sensors are within configured safe bounds."
        )
        return header + f"Field Health & Anomalies:\n{alert_str}"

    return header + _compose_structured_summary(outputs, ollama_status)

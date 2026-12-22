from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AgentToolCallTrace(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]
    result_summary: Dict[str, Any]


class AgentEvaluateResponse(BaseModel):
    decision_id: int
    farm_id: int
    ollama_used: bool
    ollama_status: str
    llm_model: str
    tools_invoked: List[AgentToolCallTrace]
    anomaly_detected: bool
    recommended_crop: Optional[str]
    irrigation_needed: bool
    recommended_irrigation_minutes: int
    estimated_water_liters: float
    fertilizer_action: str
    summary_reasoning: str
    safety_note: str
    created_at: datetime


class AgentDecisionOut(BaseModel):
    id: int
    farm_id: int
    trigger_mode: str
    ollama_used: bool
    llm_model: str
    tools_invoked_json: List[Dict[str, Any]]
    anomaly_detected: bool
    recommended_crop: Optional[str]
    irrigation_needed: bool
    recommended_irrigation_minutes: int
    estimated_water_liters: float
    fertilizer_action: str
    summary_reasoning: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class AgentChatRequest(BaseModel):
    farm_id: int
    message: str = Field(min_length=1, max_length=2000)
    history: List[ChatMessage] = Field(default_factory=list)


class AgentChatResponse(BaseModel):
    reply: str
    ollama_used: bool
    ollama_status: str
    llm_model: str
    tools_invoked: List[AgentToolCallTrace]
    farm_context_snapshot: Dict[str, Any]

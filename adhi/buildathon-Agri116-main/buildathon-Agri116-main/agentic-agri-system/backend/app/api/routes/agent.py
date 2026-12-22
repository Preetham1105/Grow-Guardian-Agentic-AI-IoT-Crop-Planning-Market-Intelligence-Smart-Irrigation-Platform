from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_farm
from app.core.config import settings
from app.core.database import get_db
from app.models.entities import AgentDecision, Farm, User
from app.schemas.agent import (
    AgentChatRequest,
    AgentChatResponse,
    AgentDecisionOut,
    AgentEvaluateResponse,
)
from app.services.agent_service import (
    answer_farmer_chat,
    check_ollama_health,
    evaluate_farm_with_agent,
)


router = APIRouter(prefix="/api/agent", tags=["Agentic AI & Chatbot"])


@router.get("/status")
async def ollama_status():
    online, detail = await check_ollama_health()
    return {
        "ollama_online": online,
        "status_detail": detail,
        "ollama_base_url": settings.OLLAMA_BASE_URL,
        "configured_model": settings.OLLAMA_MODEL,
    }


@router.post("/{farm_id}/evaluate", response_model=AgentEvaluateResponse)
async def trigger_agent_evaluation(
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    return await evaluate_farm_with_agent(db, farm, trigger_mode="manual_evaluate")


@router.get("/{farm_id}/decisions", response_model=List[AgentDecisionOut])
def list_agent_decisions(
    limit: int = Query(default=20, ge=1, le=100),
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    return (
        db.query(AgentDecision)
        .filter(AgentDecision.farm_id == farm.id)
        .order_by(desc(AgentDecision.created_at))
        .limit(limit)
        .all()
    )


@router.post("/chat", response_model=AgentChatResponse)
async def chat_with_agent(
    payload: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    farm = db.query(Farm).filter(Farm.id == payload.farm_id).first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farm not found.")
    if farm.owner_id != current_user.id and current_user.role != "agronomist":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this farm.")
    return await answer_farmer_chat(db, farm, payload)

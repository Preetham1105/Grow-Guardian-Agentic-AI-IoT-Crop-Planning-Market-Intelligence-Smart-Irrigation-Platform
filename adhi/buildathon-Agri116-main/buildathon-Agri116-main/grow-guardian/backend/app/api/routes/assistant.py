from fastapi import APIRouter, Query

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.schemas.models import AssistantChatRequest
from app.services.ollama_agent_service import check_ollama_status, handle_assistant_chat


router = APIRouter(prefix="/api/assistant", tags=["Agricultural AI Assistant"])


@router.get("/status")
async def assistant_status():
    online, detail = await check_ollama_status()
    return {
        "ollama_online": online,
        "status_detail": detail,
        "ollama_base_url": settings.OLLAMA_BASE_URL,
        "model": settings.OLLAMA_MODEL,
    }


@router.post("/chat")
async def chat_with_grow_guardian(payload: AssistantChatRequest):
    return await handle_assistant_chat(payload)


@router.get("/decisions")
def ai_decisions(farm_id: str = Query(default="farm-mandya-01")):
    raw = rtdb.get(f"ai_decisions/{farm_id}") or {}
    if not isinstance(raw, dict):
        return {"decisions": []}
    items = [v for v in raw.values() if isinstance(v, dict)]
    items.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return {"decisions": items[:20]}

"""Chat SSE 路由：多轮对话 + 流式事件。"""
import json
import logging
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..agents import orchestrator
from ..database import get_db
from ..models import Conversation, Message

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["chat"])

HISTORY_ROLES = ("user", "assistant")  # 只回放对话内容，工具消息不进 LLM 上下文


class ChatRequest(BaseModel):
    conversation_id: str | None = None
    expert_id: str = "firewall-security-expert"
    message: str


@router.post("/chat")
async def chat(req: ChatRequest, db: Session = Depends(get_db)):
    """SSE 流式对话。事件：tool_start / tool_result / content / citation / done / error。"""
    # 1. 会话管理（首次消息自动创建会话）
    if req.conversation_id:
        conv = db.query(Conversation).filter(
            Conversation.id == req.conversation_id
        ).first()
        if not conv:
            conv = Conversation(
                id=req.conversation_id, expert_id=req.expert_id, title=req.message[:50]
            )
            db.add(conv)
            db.commit()
    else:
        conv = Conversation(
            id=uuid.uuid4().hex[:16], expert_id=req.expert_id, title=req.message[:50]
        )
        db.add(conv)
        db.commit()

    # 2. 保存用户消息
    user_msg = Message(
        id=uuid.uuid4().hex[:16], conversation_id=conv.id, role="user",
        content=req.message,
    )
    db.add(user_msg)
    db.commit()

    # 3. 构建多轮上下文（当前会话内历史 + 本条消息）
    history = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at)
        .all()
    )
    llm_messages = [
        {"role": m.role, "content": m.content}
        for m in history
        if m.role in HISTORY_ROLES
    ]

    assistant_id = uuid.uuid4().hex[:16]
    conversation_id = conv.id

    async def event_stream():
        full_content = []
        tool_events = []
        citations = []
        try:
            yield _sse("conversation", {"conversation_id": conversation_id,
                                        "message_id": assistant_id})
            async for evt in orchestrator.run(llm_messages):
                if evt["event"] == "content":
                    full_content.append(evt["data"])
                elif evt["event"] == "tool_start":
                    tool_events.append({**evt["data"], "status": "running"})
                elif evt["event"] == "tool_result":
                    tool_events = [
                        t if t["tool"] != evt["data"]["tool"] else {**evt["data"], "status": "done"}
                        for t in tool_events
                    ]
                elif evt["event"] == "citation":
                    citations = evt["data"]
                elif evt["event"] == "meta":
                    tool_events = evt["data"].get("tool_events", tool_events)
                yield _sse(evt["event"], evt["data"])
            yield _sse("done", {"message_id": assistant_id})
        except Exception as e:  # noqa: BLE001
            logger.exception("Chat 流式处理失败")
            yield _sse("error", {"message": str(e)})
        finally:
            # 4. 持久化助手消息（含工具事件与引用）
            msg = Message(
                id=assistant_id,
                conversation_id=conversation_id,
                role="assistant",
                content="".join(full_content),
                tool_events=tool_events,
                citations=citations,
            )
            db.add(msg)
            conv_ref = db.query(Conversation).filter(
                Conversation.id == conversation_id
            ).first()
            if conv_ref:
                conv_ref.updated_at = conv_ref.updated_at  # 触发 onupdate
            db.commit()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Conversation-Id": conversation_id,
        },
    )


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

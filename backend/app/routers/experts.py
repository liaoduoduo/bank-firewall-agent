"""专家与种子数据。"""
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Conversation, Expert, Message

router = APIRouter(prefix="/api", tags=["experts"])

SEED_EXPERTS = [
    {
        "id": "firewall-security-expert",
        "name": "防火墙安全专家",
        "description": "依据国标/行业标准/行内规范，对防火墙配置进行安全分析与合规建议。只分析、只建议，不修改防火墙。",
        "system_prompt": "",
    }
]


@router.get("/experts")
def list_experts(db: Session = Depends(get_db)):
    experts = db.query(Expert).all()
    if not experts:
        for e in SEED_EXPERTS:
            db.add(Expert(**e))
        db.commit()
        experts = db.query(Expert).all()
    return [
        {"id": e.id, "name": e.name, "description": e.description} for e in experts
    ]


@router.get("/conversations")
def list_conversations(expert_id: str | None = None, db: Session = Depends(get_db)):
    """会话列表（左侧栏）。"""
    query = db.query(Conversation).order_by(Conversation.updated_at.desc())
    if expert_id:
        query = query.filter(Conversation.expert_id == expert_id)
    return [
        {
            "id": c.id,
            "title": c.title,
            "expert_id": c.expert_id,
            "created_at": c.created_at.isoformat(),
            "updated_at": c.updated_at.isoformat(),
        }
        for c in query.all()
    ]


@router.get("/conversations/{conversation_id}/messages")
def get_messages(conversation_id: str, db: Session = Depends(get_db)):
    """某个会话的全部消息（多轮上下文 + 历史回放）。"""
    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
        .all()
    )
    return [
        {
            "id": m.id,
            "role": m.role,
            "content": m.content,
            "tool_events": m.tool_events or [],
            "citations": m.citations or [],
            "created_at": m.created_at.isoformat(),
        }
        for m in msgs
    ]


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        return {"ok": False, "error": "会话不存在"}
    db.query(Message).filter(Message.conversation_id == conversation_id).delete()
    db.delete(conv)
    db.commit()
    return {"ok": True}


@router.patch("/conversations/{conversation_id}")
def rename_conversation(conversation_id: str, body: dict, db: Session = Depends(get_db)):
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        return {"ok": False, "error": "会话不存在"}
    conv.title = body.get("title", conv.title)[:200]
    db.commit()
    return {"ok": True, "id": conv.id, "title": conv.title}


def new_conversation(db: Session, expert_id: str, title: str = "新对话") -> Conversation:
    conv = Conversation(id=uuid.uuid4().hex[:16], expert_id=expert_id, title=title)
    db.add(conv)
    db.commit()
    return conv

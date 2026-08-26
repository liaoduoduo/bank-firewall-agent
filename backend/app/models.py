"""数据库模型：experts / conversations / messages / baselines / baseline_documents /
baseline_firewall_snapshots / scan_results / reports。"""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Expert(Base):
    """AI 专家（当前提供：防火墙安全专家）。"""

    __tablename__ = "experts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    system_prompt: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Conversation(Base):
    """会话。"""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(String(256), default="新对话")
    expert_id: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow, onupdate=utcnow
    )

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", order_by="Message.created_at"
    )


class Message(Base):
    """消息（含工具调用与引用的结构化记录）。"""

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"))
    role: Mapped[str] = mapped_column(String(16))  # user / assistant
    content: Mapped[str] = mapped_column(Text, default="")
    tool_events: Mapped[list] = mapped_column(JSON, default=list)  # Tool Activity
    citations: Mapped[list] = mapped_column(JSON, default=list)  # 标准引用
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class Baseline(Base):
    """基线 = 标准快照 + 防火墙配置快照（冻结，不随当前数据变化）。"""

    __tablename__ = "baselines"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(256))
    document_directory: Mapped[str] = mapped_column(String(256))  # 标准目录
    document_version: Mapped[str] = mapped_column(String(64))  # 标准版本
    document_snapshot: Mapped[dict] = mapped_column(JSON)  # 标准内容快照
    firewall_id: Mapped[str] = mapped_column(String(64))
    firewall_snapshot: Mapped[dict] = mapped_column(JSON)  # 防火墙配置快照
    hash: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    documents: Mapped[list["BaselineDocument"]] = relationship(back_populates="baseline")
    snapshots: Mapped[list["BaselineFirewallSnapshot"]] = relationship(
        back_populates="baseline"
    )


class BaselineDocument(Base):
    """基线标准文档（从标准快照展开，便于追溯）。"""

    __tablename__ = "baseline_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    baseline_id: Mapped[str] = mapped_column(ForeignKey("baselines.id"))
    doc_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(256))
    chapter: Mapped[str] = mapped_column(String(256), default="")
    clauses: Mapped[list] = mapped_column(JSON, default=list)

    baseline: Mapped[Baseline] = relationship(back_populates="documents")


class BaselineFirewallSnapshot(Base):
    """基线防火墙快照（规则数量等摘要信息）。"""

    __tablename__ = "baseline_firewall_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    baseline_id: Mapped[str] = mapped_column(ForeignKey("baselines.id"))
    firewall_id: Mapped[str] = mapped_column(String(64))
    firewall_name: Mapped[str] = mapped_column(String(128), default="")
    rule_count: Mapped[int] = mapped_column(Integer, default=0)
    snapshot: Mapped[dict] = mapped_column(JSON)

    baseline: Mapped[Baseline] = relationship(back_populates="snapshots")


class ScanResult(Base):
    """一次合规扫描的结果。"""

    __tablename__ = "scan_results"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    baseline_id: Mapped[str] = mapped_column(String(64), default="")  # 关联基线（可为空）
    firewall_id: Mapped[str] = mapped_column(String(64))
    document_directory: Mapped[str] = mapped_column(String(256), default="")
    document_version: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="COMPLETED")
    summary: Mapped[dict] = mapped_column(JSON, default=dict)  # 总数/合规/不合规/证据不足
    items: Mapped[list] = mapped_column(JSON, default=list)  # 逐项检查结果
    config_diff: Mapped[list] = mapped_column(JSON, default=list)  # 配置变化（重扫时）
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Report(Base):
    """PDF 报告。"""

    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    scan_id: Mapped[str] = mapped_column(String(64))
    file_name: Mapped[str] = mapped_column(String(256))
    file_path: Mapped[str] = mapped_column(String(512))
    file_size: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

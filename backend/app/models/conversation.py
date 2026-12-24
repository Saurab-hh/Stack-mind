import uuid

from sqlalchemy import ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import JSONBCompat, UUIDTimestampMixin


class Conversation(UUIDTimestampMixin, Base):
    """Repository-scoped RAG conversation."""

    __tablename__ = "conversations"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    repository_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), default="New Conversation", nullable=False)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
    )


class Message(UUIDTimestampMixin, Base):
    """Single message within a repository conversation."""

    __tablename__ = "messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list] = mapped_column(JSONBCompat, default=list, nullable=False)
    retrieval_mode: Mapped[str] = mapped_column(
        String(64), default="dependency_hybrid", nullable=False
    )
    model_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    completion_tokens: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    retrieval_latency_ms: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    llm_latency_ms: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    estimated_cost_usd: Mapped[float] = mapped_column(
        Numeric(10, 6), default=0.0, server_default="0", nullable=False
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")

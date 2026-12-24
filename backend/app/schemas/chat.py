import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreateRequest(BaseModel):
    title: str = Field(default="New Conversation", min_length=1, max_length=255)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    repository_version_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ChatMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    mode: Literal["vector", "bm25", "bm25_vector", "dependency_hybrid"] = "dependency_hybrid"
    top_k: int = Field(default=8, ge=1, le=20)


class CitationItem(BaseModel):
    chunk_id: str
    file_path: str
    start_line: int
    end_line: int
    symbol_name: str | None = None
    qualified_name: str | None = None
    score: float
    retrieval_method: str
    retrieval_reason: str
    snippet_preview: str = ""


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    citations: list[CitationItem] = Field(default_factory=list)
    retrieval_mode: str
    model_provider: str | None = None
    model_name: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    retrieval_latency_ms: int = 0
    llm_latency_ms: int = 0
    estimated_cost_usd: float = 0.0
    created_at: datetime


class ChatTurnResponse(BaseModel):
    conversation: ConversationResponse
    user_message: MessageResponse
    assistant_message: MessageResponse

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.v1.intelligence import _get_latest_ingested_version
from app.api.v1.repositories import _get_owned_repository
from app.core.database import get_db
from app.models.conversation import Conversation, Message
from app.models.repository import Repository, RepositoryVersion
from app.models.user import User
from app.schemas.chat import (
    ChatMessageRequest,
    ChatTurnResponse,
    ConversationCreateRequest,
    ConversationResponse,
    MessageResponse,
)
from app.services.llm.provider import LLMConfigError, LLMProviderError
from app.services.rag.chat_service import answer_repository_question

router = APIRouter(tags=["Repository RAG Chat"])


def _get_owned_conversation(
    db: Session, conv_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[Conversation, RepositoryVersion, Repository]:
    conv = db.scalar(select(Conversation).where(Conversation.id == conv_id))
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    if conv.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this conversation.",
        )
    version = db.scalar(
        select(RepositoryVersion).where(RepositoryVersion.id == conv.repository_version_id)
    )
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Repository version not found."
        )
    repo = db.scalar(select(Repository).where(Repository.id == version.repository_id))
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found.")
    return conv, version, repo


@router.post(
    "/repositories/{repo_id}/conversations",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a repository-scoped RAG conversation",
)
def create_conversation(
    repo_id: uuid.UUID,
    payload: ConversationCreateRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Create a conversation bound to the latest ingested repository version."""
    repo = _get_owned_repository(db, repo_id, current_user.id)
    version = _get_latest_ingested_version(db, repo.id)
    conv = Conversation(
        user_id=current_user.id,
        repository_version_id=version.id,
        title=payload.title if payload else "New Conversation",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return ConversationResponse.model_validate(conv)


@router.get(
    "/repositories/{repo_id}/conversations",
    response_model=list[ConversationResponse],
    summary="List conversations for a repository",
)
def list_conversations(
    repo_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    """List user conversations across versions of a repository."""
    _get_owned_repository(db, repo_id, current_user.id)
    convs = db.scalars(
        select(Conversation)
        .join(RepositoryVersion, Conversation.repository_version_id == RepositoryVersion.id)
        .where(
            RepositoryVersion.repository_id == repo_id,
            Conversation.user_id == current_user.id,
        )
        .order_by(desc(Conversation.updated_at))
    ).all()
    return [ConversationResponse.model_validate(c) for c in convs]


@router.delete(
    "/conversations/{conv_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a conversation and its messages",
)
def delete_conversation(
    conv_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    """Delete a conversation owned by the current user."""
    conv, _, _ = _get_owned_conversation(db, conv_id, current_user.id)
    db.delete(conv)
    db.commit()
    return {"deleted": True}


@router.get(
    "/conversations/{conv_id}/messages",
    response_model=list[MessageResponse],
    summary="Retrieve conversation messages with citations",
)
def list_messages(
    conv_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MessageResponse]:
    """Return ordered chat history for a conversation."""
    conv, _, _ = _get_owned_conversation(db, conv_id, current_user.id)
    msgs = db.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(asc(Message.created_at))
    ).all()
    return [MessageResponse.model_validate(m) for m in msgs]


@router.post(
    "/conversations/{conv_id}/messages",
    response_model=ChatTurnResponse,
    summary="Ask a question about the repository using Dependency-Aware Hybrid RAG",
)
def send_chat_message(
    conv_id: uuid.UUID,
    payload: ChatMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatTurnResponse:
    """Run hybrid retrieval + configured LLM and return cited answer + observability metrics."""
    conv, version, repo = _get_owned_conversation(db, conv_id, current_user.id)
    if version.total_chunks == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Repository must be indexed before starting AI chat. Click Index Repository first."
            ),
        )

    try:
        user_msg, assistant_msg = answer_repository_question(
            db=db,
            repo=repo,
            version=version,
            conversation=conv,
            question=payload.content,
            mode=payload.mode,
            top_k=payload.top_k,
        )
    except LLMConfigError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    db.refresh(conv)
    return ChatTurnResponse(
        conversation=ConversationResponse.model_validate(conv),
        user_message=MessageResponse.model_validate(user_msg),
        assistant_message=MessageResponse.model_validate(assistant_msg),
    )

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import JSONBCompat, UUIDTimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class Repository(UUIDTimestampMixin, Base):
    """Registered GitHub repository owned by a user."""

    __tablename__ = "repositories"
    __table_args__ = (UniqueConstraint("owner_id", "full_name", name="uq_owner_repo_full_name"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    github_repo_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    html_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    clone_url: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    default_branch: Mapped[str] = mapped_column(String(100), default="main", nullable=False)
    is_private: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    size_kb: Mapped[int | None] = mapped_column(Integer, nullable=True)
    primary_language: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language_stats: Mapped[dict] = mapped_column(JSONBCompat, default=dict, nullable=False)
    last_ingested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ingestion_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)

    owner: Mapped["User"] = relationship(back_populates="repositories")
    versions: Mapped[list["RepositoryVersion"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
    )


class RepositoryVersion(UUIDTimestampMixin, Base):
    """Specific commit snapshot of a repository."""

    __tablename__ = "repository_versions"
    __table_args__ = (UniqueConstraint("repository_id", "commit_sha", name="uq_repo_commit_sha"),)

    repository_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    branch: Mapped[str] = mapped_column(String(100), nullable=False)
    local_path: Mapped[str] = mapped_column(Text, nullable=False)
    graph_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    bm25_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    index_status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    total_files: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    supported_files: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_chunks: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    repository: Mapped["Repository"] = relationship(back_populates="versions")
    indexing_jobs: Mapped[list["IndexingJob"]] = relationship(
        back_populates="repository_version",
        cascade="all, delete-orphan",
    )
    files: Mapped[list["RepositoryFile"]] = relationship(
        back_populates="repository_version",
        cascade="all, delete-orphan",
    )
    code_chunks: Mapped[list["CodeChunk"]] = relationship(
        back_populates="repository_version",
        cascade="all, delete-orphan",
    )
    symbols: Mapped[list["CodeSymbol"]] = relationship(
        back_populates="repository_version",
        cascade="all, delete-orphan",
    )
    dependency_edges: Mapped[list["DependencyEdge"]] = relationship(
        back_populates="repository_version",
        cascade="all, delete-orphan",
    )
    indexing_metadata: Mapped["IndexingMetadata | None"] = relationship(
        back_populates="repository_version",
        cascade="all, delete-orphan",
        uselist=False,
    )


class IndexingJob(UUIDTimestampMixin, Base):
    """Asynchronous ingestion and indexing pipeline job tracking."""

    __tablename__ = "indexing_jobs"

    repository_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_type: Mapped[str] = mapped_column(String(32), default="ingestion", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="PENDING", nullable=False)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stage_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    repository_version: Mapped["RepositoryVersion"] = relationship(back_populates="indexing_jobs")


class RepositoryFile(UUIDTimestampMixin, Base):
    """Filtered source file extracted during Phase 2 ingestion for Phase 3 parsing."""

    __tablename__ = "repository_files"
    __table_args__ = (
        UniqueConstraint("repository_version_id", "file_path", name="uq_version_file_path"),
    )

    repository_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    language: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    repository_version: Mapped["RepositoryVersion"] = relationship(back_populates="files")


class CodeChunk(UUIDTimestampMixin, Base):
    """AST-parsed code unit stored for hybrid lexical + semantic + graph retrieval."""

    __tablename__ = "code_chunks"
    __table_args__ = (Index("ix_code_chunks_version_file", "repository_version_id", "file_path"),)

    repository_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    language: Mapped[str] = mapped_column(String(64), nullable=False)
    chunk_type: Mapped[str] = mapped_column(String(32), nullable=False)
    symbol_name: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    qualified_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_symbol: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    docstring: Mapped[str | None] = mapped_column(Text, nullable=True)
    imports: Mapped[list] = mapped_column(JSONBCompat, default=list, nullable=False)
    calls: Mapped[list] = mapped_column(JSONBCompat, default=list, nullable=False)
    chroma_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)

    repository_version: Mapped["RepositoryVersion"] = relationship(back_populates="code_chunks")


class CodeSymbol(UUIDTimestampMixin, Base):
    """Extracted symbol index record (functions, classes, methods, imports, references)."""

    __tablename__ = "code_symbols"
    __table_args__ = (
        Index("ix_code_symbols_version_name", "repository_version_id", "symbol_name"),
        Index("ix_code_symbols_version_file", "repository_version_id", "file_path"),
    )

    repository_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(64), nullable=False)
    symbol_name: Mapped[str] = mapped_column(String(255), nullable=False)
    qualified_name: Mapped[str] = mapped_column(Text, nullable=False)
    symbol_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    parent_symbol: Mapped[str | None] = mapped_column(String(255), nullable=True)
    start_line: Mapped[int] = mapped_column(Integer, nullable=False)
    end_line: Mapped[int] = mapped_column(Integer, nullable=False)
    signature: Mapped[str | None] = mapped_column(Text, nullable=True)
    docstring: Mapped[str | None] = mapped_column(Text, nullable=True)

    repository_version: Mapped["RepositoryVersion"] = relationship(back_populates="symbols")


class DependencyEdge(UUIDTimestampMixin, Base):
    """Directed dependency relationship persisted alongside the NetworkX graph."""

    __tablename__ = "dependency_edges"
    __table_args__ = (
        Index("ix_dep_edges_version_type", "repository_version_id", "relationship_type"),
    )

    repository_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_node: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    target_node: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    source_file: Mapped[str] = mapped_column(Text, index=True, nullable=False)
    target_file: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    relationship_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSONBCompat, default=dict, nullable=False)

    repository_version: Mapped["RepositoryVersion"] = relationship(
        back_populates="dependency_edges"
    )


class IndexingMetadata(UUIDTimestampMixin, Base):
    """Reproducibility and experiment metadata for an indexed repository version."""

    __tablename__ = "indexing_metadata"

    repository_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("repository_versions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    commit_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_provider: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    embedding_model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_config: Mapped[dict] = mapped_column(JSONBCompat, default=dict, nullable=False)
    retrieval_config: Mapped[dict] = mapped_column(JSONBCompat, default=dict, nullable=False)
    indexing_duration_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    symbol_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    graph_node_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    graph_edge_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    repository_version: Mapped["RepositoryVersion"] = relationship(
        back_populates="indexing_metadata"
    )

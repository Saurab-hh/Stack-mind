import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IndexingSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    repository_id: uuid.UUID
    repository_version_id: uuid.UUID
    commit_sha: str
    index_status: str
    parser_version: str | None = None
    embedding_provider: str | None = None
    embedding_model: str | None = None
    embedding_model_version: str | None = None
    embedding_config: dict = Field(default_factory=dict)
    retrieval_config: dict = Field(default_factory=dict)
    indexing_duration_ms: int = 0
    chunk_count: int = 0
    symbol_count: int = 0
    graph_node_count: int = 0
    graph_edge_count: int = 0
    embedding_count: int = 0
    indexed_at: datetime | None = None


class CodeSymbolResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    file_path: str
    language: str
    symbol_name: str
    qualified_name: str
    symbol_type: str
    parent_symbol: str | None = None
    start_line: int
    end_line: int
    signature: str | None = None
    docstring: str | None = None


class SymbolListResponse(BaseModel):
    repository_id: uuid.UUID
    commit_sha: str
    total: int
    items: list[CodeSymbolResponse]


class DependencyGraphNode(BaseModel):
    id: str
    position: dict[str, float]
    data: dict


class DependencyGraphEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    data: dict


class DependencyGraphResponse(BaseModel):
    repository_id: uuid.UUID
    commit_sha: str
    total_nodes: int
    total_edges: int
    nodes: list[DependencyGraphNode]
    edges: list[DependencyGraphEdge]


class FileDependenciesResponse(BaseModel):
    file_path: str
    imports: list[str]
    imported_by: list[str]
    symbols: list[dict]


class ImpactAnalysisRequest(BaseModel):
    target: str = Field(min_length=1, max_length=300)
    max_depth: int = Field(default=2, ge=1, le=5)


class ImpactAnalysisResponse(BaseModel):
    target: str
    found: bool
    affected_files: list[dict]
    affected_symbols: list[dict]


class CodeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    mode: Literal["vector", "bm25", "bm25_vector", "dependency_hybrid"] = "dependency_hybrid"
    top_k: int = Field(default=10, ge=1, le=50)
    file_path_filter: str | None = Field(default=None, max_length=300)
    language_filter: str | None = Field(default=None, max_length=64)


class RetrievedChunkItem(BaseModel):
    chunk_id: str
    file_path: str
    language: str
    chunk_type: str
    symbol_name: str | None = None
    qualified_name: str | None = None
    start_line: int
    end_line: int
    content: str
    score: float
    retrieval_method: str
    retrieval_reason: str


class CodeSearchResponse(BaseModel):
    repository_id: uuid.UUID
    commit_sha: str
    mode: str
    latency_ms: float
    retrieval_config: dict
    total: int
    results: list[RetrievedChunkItem]


class HubFileMetric(BaseModel):
    file_path: str
    in_degree: int
    out_degree: int
    pagerank: float


class GraphMetricsResponse(BaseModel):
    repository_id: uuid.UUID
    commit_sha: str
    total_nodes: int
    total_edges: int
    file_count: int
    edge_type_counts: dict[str, int]
    circular_dependencies: list[list[str]]
    top_hub_files: list[HubFileMetric]


class DependencyPathStep(BaseModel):
    from_file: str
    to_file: str
    relationship: str


class DependencyPathResponse(BaseModel):
    source_file: str
    target_file: str
    connected: bool
    steps: list[DependencyPathStep]

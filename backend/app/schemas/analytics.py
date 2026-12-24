from pydantic import BaseModel


class SeverityCountItem(BaseModel):
    severity: str
    count: int


class AnalyticsOverviewResponse(BaseModel):
    repositories_count: int
    indexed_repositories_count: int
    total_chunks: int
    total_symbols: int
    total_bugs: int
    bugs_by_severity: list[SeverityCountItem]
    total_reviews: int
    total_tests: int
    total_executions: int
    test_pass_rate: float
    total_patches: int
    approved_patches: int
    verified_patches: int
    total_sessions: int
    total_tokens: int
    total_cost_usd: float
    avg_latency_ms: float


class RetrievalSystemMetrics(BaseModel):
    mode: str
    precision_at_5: float
    recall_at_5: float
    precision_at_10: float
    recall_at_10: float
    mrr: float
    avg_latency_ms: float


class RetrievalEvalResponse(BaseModel):
    available: bool
    experiment_name: str | None = None
    repository: str | None = None
    commit_sha: str | None = None
    embedding_model: str | None = None
    num_queries: int = 0
    generated_at: str | None = None
    systems: list[RetrievalSystemMetrics] = []

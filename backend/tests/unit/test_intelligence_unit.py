import uuid
from pathlib import Path

import pytest

from app.services.graph.builder import (
    analyze_impact,
    build_dependency_graph,
    export_for_react_flow,
    get_file_dependencies,
    load_graph,
    save_graph,
)
from app.services.intelligence.ast_parser import ASTParserRegistry
from app.services.intelligence.chunker import build_structural_chunks
from app.services.rag.bm25_index import BM25CodeIndex, tokenize_code
from app.services.rag.embeddings import (
    DeterministicHashEmbeddingProvider,
    EmbeddingProviderError,
    GeminiEmbeddingProvider,
    OpenAIEmbeddingProvider,
)
from app.services.rag.vector_store import ChromaVectorStore


def test_python_js_ts_ast_parsing_and_syntax_error_resilience() -> None:
    registry = ASTParserRegistry()

    py_code = (
        "from .utils import helper\n\n"
        "class BaseService:\n"
        "    pass\n\n"
        "class AuthService(BaseService):\n"
        "    '''Handles authentication.'''\n"
        "    def verify_user(self, token: str) -> bool:\n"
        "        return helper(token)\n"
    )
    py_res = registry.parse_file("app/auth.py", "Python", py_code)
    assert py_res.has_syntax_errors is False
    sym_names = {s.symbol_name: s.symbol_type for s in py_res.symbols}
    assert sym_names["BaseService"] == "class"
    assert sym_names["AuthService"] == "class"
    assert sym_names["verify_user"] == "method"
    assert any(inh.base_name == "BaseService" for inh in py_res.inheritances)
    assert any(call.callee_name == "helper" for call in py_res.calls)

    ts_code = (
        "import { apiFetch } from './client';\n"
        "export interface UserDTO { id: string }\n"
        "export class RepoClient extends BaseClient {\n"
        "  fetchAll() { return apiFetch('/repos'); }\n"
        "}\n"
        "export const formatName = (name: string) => name.trim();\n"
    )
    ts_res = registry.parse_file("src/repo.ts", "TypeScript", ts_code)
    assert ts_res.has_syntax_errors is False
    ts_syms = {s.symbol_name: s.symbol_type for s in ts_res.symbols}
    assert ts_syms["UserDTO"] == "interface"
    assert ts_syms["RepoClient"] == "class"
    assert ts_syms["fetchAll"] == "method"
    assert ts_syms["formatName"] == "function"
    assert any(inh.base_name == "BaseClient" for inh in ts_res.inheritances)

    js_code = (
        "import React from 'react';\n"
        "function renderBadge(label) { return label.toUpperCase(); }\n"
    )
    js_res = registry.parse_file("src/badge.js", "JavaScript", js_code)
    assert any(s.symbol_name == "renderBadge" for s in js_res.symbols)

    # Malformed Python still extracts valid symbols without raising
    broken_py = "def good_fn():\n    return 1\n\ndef broken_fn(:\n    pass\n"
    broken_res = registry.parse_file("app/broken.py", "Python", broken_py)
    assert broken_res.has_syntax_errors is True
    assert any(s.symbol_name == "good_fn" for s in broken_res.symbols)


def test_structural_chunking_boundaries_and_deduplication() -> None:
    registry = ASTParserRegistry()
    code = (
        "import os\n\n"
        "class Calculator:\n"
        "    def add(self, a: int, b: int) -> int:\n"
        "        return a + b\n"
    )
    parsed = registry.parse_file("calc.py", "Python", code)
    version_id = uuid.uuid4()
    chunks = build_structural_chunks(version_id, "calc.py", "Python", code, parsed)

    assert len(chunks) >= 2
    method_chunk = next(c for c in chunks if c.symbol_name == "add")
    assert method_chunk.parent_symbol == "Calculator"
    assert method_chunk.start_line == 4
    assert method_chunk.end_line == 5
    assert "return a + b" in method_chunk.content
    assert len(method_chunk.content_hash) == 64

    # Deterministic IDs remain identical across repeated runs
    chunks_again = build_structural_chunks(version_id, "calc.py", "Python", code, parsed)
    assert [c.chunk_id for c in chunks] == [c.chunk_id for c in chunks_again]


def test_dependency_graph_serialization_and_impact_analysis(tmp_path: Path) -> None:
    registry = ASTParserRegistry()
    files = [
        ("app/utils.py", "Python", "def sanitize(x: str) -> str:\n    return x.strip()\n"),
        (
            "app/service.py",
            "Python",
            "from app.utils import sanitize\n\n"
            "def process_input(val: str) -> str:\n"
            "    return sanitize(val)\n",
        ),
        (
            "app/routes.py",
            "Python",
            "from app.service import process_input\n\n"
            "def handle_req(payload: str) -> str:\n"
            "    return process_input(payload)\n",
        ),
    ]
    parse_results = [registry.parse_file(fp, lang, src) for fp, lang, src in files]
    graph, edges = build_dependency_graph(parse_results)

    rel_types = {e.relationship_type for e in edges}
    assert {"DEFINES", "IMPORTS", "CALLS"}.issubset(rel_types)

    graph_path = tmp_path / "graph.json"
    save_graph(graph, graph_path)
    loaded = load_graph(graph_path)
    assert loaded.number_of_nodes() == graph.number_of_nodes()
    assert loaded.number_of_edges() == graph.number_of_edges()

    deps = get_file_dependencies(loaded, "app/service.py")
    assert deps["imports"] == ["app/utils.py"]
    assert deps["imported_by"] == ["app/routes.py"]

    impact = analyze_impact(loaded, "app/utils.py", max_depth=2)
    assert impact["found"] is True
    affected_fps = {item["file_path"] for item in impact["affected_files"]}
    assert {"app/service.py", "app/routes.py"}.issubset(affected_fps)

    rf = export_for_react_flow(loaded, scope="file")
    assert len(rf["nodes"]) == 3
    assert len(rf["edges"]) == 2


def test_bm25_chromadb_and_mocked_embedding_providers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Identifier-aware tokenization
    tokens = tokenize_code("getUserAuthToken snake_case_fn")
    assert "getuserauthtoken" in tokens
    assert "auth" in tokens
    assert "snake" in tokens

    registry = ASTParserRegistry()
    code_a = "def verify_jwt_signature(token: str) -> bool:\n    return bool(token)\n"
    code_b = "def render_markdown_table(rows: list) -> str:\n    return ''\n"
    vid_a = uuid.uuid4()
    vid_b = uuid.uuid4()
    repo_a = uuid.uuid4()
    repo_b = uuid.uuid4()

    chunks_a = build_structural_chunks(
        vid_a, "auth.py", "Python", code_a, registry.parse_file("auth.py", "Python", code_a)
    )
    chunks_b = build_structural_chunks(
        vid_b, "md.py", "Python", code_b, registry.parse_file("md.py", "Python", code_b)
    )

    bm25 = BM25CodeIndex.from_chunks(chunks_a + chunks_b)
    bm25_path = tmp_path / "bm25.json"
    bm25.save(bm25_path)
    loaded_bm25 = BM25CodeIndex.load(bm25_path)
    hits = loaded_bm25.search("jwt signature", top_k=5)
    assert hits and hits[0].file_path == "auth.py"

    embedder = DeterministicHashEmbeddingProvider()
    store = ChromaVectorStore(persist_dir=str(tmp_path / "chroma"))
    store.upsert_chunks(
        repo_a, vid_a, chunks_a, embedder.embed_documents([c.content for c in chunks_a])
    )
    store.upsert_chunks(
        repo_b, vid_b, chunks_b, embedder.embed_documents([c.content for c in chunks_b])
    )

    q_emb = embedder.embed_query("verify jwt token")
    res_a = store.search(repo_a, vid_a, q_emb, top_k=5)
    assert len(res_a) == 1 and res_a[0].file_path == "auth.py"

    # Mocked Gemini/OpenAI embedding API failure handling
    class _FailResp:
        status_code = 429

        def json(self):
            return {}

    class _FailClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, *_args, **_kwargs):
            return _FailResp()

    monkeypatch.setattr("app.services.rag.embeddings.httpx.Client", _FailClient)
    monkeypatch.setattr("app.services.rag.embeddings.time.sleep", lambda _s: None)

    gemini = GeminiEmbeddingProvider(api_key="dummy-key", max_retries=2)
    with pytest.raises(EmbeddingProviderError):
        gemini.embed_documents(["hello"])

    openai = OpenAIEmbeddingProvider(api_key="dummy-key", max_retries=2)
    with pytest.raises(EmbeddingProviderError):
        openai.embed_documents(["hello"])

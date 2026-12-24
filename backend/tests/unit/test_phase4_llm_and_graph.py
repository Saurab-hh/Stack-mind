import pytest

from app.services.graph.builder import (
    analyze_graph_metrics,
    build_dependency_graph,
    find_dependency_path,
)
from app.services.intelligence.ast_parser import ASTParserRegistry
from app.services.llm.provider import (
    GeminiLLMProvider,
    LLMConfigError,
    LLMMessage,
    LLMProviderError,
    OpenAILLMProvider,
)


def test_graph_metrics_cycle_detection_and_shortest_path() -> None:
    registry = ASTParserRegistry()
    files = [
        ("pkg/a.py", "Python", "from pkg import b\n\ndef fa():\n    return b.fb()\n"),
        ("pkg/b.py", "Python", "from pkg import c\n\ndef fb():\n    return c.fc()\n"),
        ("pkg/c.py", "Python", "from pkg import a\n\ndef fc():\n    return 1\n"),
    ]
    parse_results = [registry.parse_file(fp, lang, src) for fp, lang, src in files]
    graph, _ = build_dependency_graph(parse_results)

    metrics = analyze_graph_metrics(graph, top_n=5)
    assert metrics["file_count"] == 3
    assert len(metrics["circular_dependencies"]) >= 1
    assert metrics["edge_type_counts"]["IMPORTS"] == 3
    assert len(metrics["top_hub_files"]) == 3

    path = find_dependency_path(graph, "pkg/a.py", "pkg/c.py")
    assert path["connected"] is True
    assert [s["to_file"] for s in path["steps"]] == ["pkg/b.py", "pkg/c.py"]

    missing = find_dependency_path(graph, "pkg/a.py", "pkg/nonexistent.py")
    assert missing["connected"] is False


def test_llm_providers_config_retry_and_token_observability(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(LLMConfigError):
        GeminiLLMProvider(api_key="")
    with pytest.raises(LLMConfigError):
        OpenAILLMProvider(api_key="")

    class _Resp:
        def __init__(self, code: int, data: dict) -> None:
            self.status_code = code
            self._data = data

        def json(self) -> dict:
            return self._data

    class _MockClient:
        def __init__(self, **_kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, url: str, **_kwargs):
            if "generativelanguage" in url:
                return _Resp(
                    200,
                    {
                        "candidates": [
                            {"content": {"parts": [{"text": "Explained src/app.py:1-5."}]}}
                        ],
                        "usageMetadata": {"promptTokenCount": 120, "candidatesTokenCount": 40},
                    },
                )
            return _Resp(
                200,
                {
                    "choices": [{"message": {"content": "OpenAI explanation."}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50},
                },
            )

    monkeypatch.setattr("app.services.llm.provider.httpx.Client", _MockClient)
    gemini = GeminiLLMProvider(api_key="test-key", model_name="gemini-2.5-flash")
    g_res = gemini.generate(
        [LLMMessage(role="system", content="sys"), LLMMessage(role="user", content="hi")]
    )
    assert g_res.prompt_tokens == 120
    assert g_res.completion_tokens == 40
    assert g_res.estimated_cost_usd > 0

    openai = OpenAILLMProvider(api_key="test-key", model_name="gpt-4o-mini")
    o_res = openai.generate([LLMMessage(role="user", content="hi")])
    assert o_res.content == "OpenAI explanation."
    assert o_res.prompt_tokens == 100

    # Test retry exhaustion on 429
    class _RateLimitedClient(_MockClient):
        def post(self, url: str, **_kwargs):
            return _Resp(429, {})

    monkeypatch.setattr("app.services.llm.provider.httpx.Client", _RateLimitedClient)
    monkeypatch.setattr("app.services.llm.provider.time.sleep", lambda _s: None)
    with pytest.raises(LLMProviderError, match="429"):
        GeminiLLMProvider(api_key="test-key", max_retries=2).generate(
            [LLMMessage(role="user", content="hi")]
        )

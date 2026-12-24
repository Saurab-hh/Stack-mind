import json
import re
from dataclasses import dataclass
from pathlib import Path

from rank_bm25 import BM25Plus

from app.services.intelligence.models import ParsedChunk

_WORD_RE = re.compile(r"[A-Za-z0-9_]+")
_CAMEL_SPLIT_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")


def tokenize_code(text: str) -> list[str]:
    """Identifier-aware tokenizer splitting camelCase, PascalCase, and snake_case."""
    tokens: list[str] = []
    for raw in _WORD_RE.findall(text):
        lower_raw = raw.lower()
        tokens.append(lower_raw)
        # Split snake_case and camelCase sub-tokens for stronger code matching
        for snake_part in raw.split("_"):
            if not snake_part:
                continue
            for camel_part in _CAMEL_SPLIT_RE.split(snake_part):
                sub = camel_part.lower()
                if sub and sub != lower_raw:
                    tokens.append(sub)
    return tokens


@dataclass(frozen=True)
class BM25Hit:
    chunk_id: str
    file_path: str
    symbol_name: str | None
    score: float


class BM25CodeIndex:
    """In-memory and JSON-serializable BM25 lexical index for code chunks."""

    def __init__(self, entries: list[dict] | None = None) -> None:
        self._entries: list[dict] = entries or []
        self._corpus_tokens: list[list[str]] = [e["tokens"] for e in self._entries]
        self._token_sets: list[set[str]] = [set(toks) for toks in self._corpus_tokens]
        self._bm25: BM25Plus | None = (
            BM25Plus(self._corpus_tokens) if self._corpus_tokens else None
        )

    @classmethod
    def from_chunks(cls, chunks: list[ParsedChunk]) -> "BM25CodeIndex":
        entries: list[dict] = []
        for c in chunks:
            searchable = " ".join(
                filter(
                    None,
                    [
                        c.file_path,
                        c.symbol_name or "",
                        c.qualified_name or "",
                        c.docstring or "",
                        c.content,
                    ],
                )
            )
            tokens = tokenize_code(searchable)
            if not tokens:
                tokens = ["empty"]
            entries.append(
                {
                    "chunk_id": c.chunk_id,
                    "file_path": c.file_path,
                    "symbol_name": c.symbol_name,
                    "language": c.language,
                    "tokens": tokens,
                }
            )
        return cls(entries)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self._entries), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "BM25CodeIndex":
        entries = json.loads(path.read_text(encoding="utf-8"))
        return cls(entries)

    def search(
        self,
        query: str,
        top_k: int = 10,
        file_path_filter: str | None = None,
        language_filter: str | None = None,
    ) -> list[BM25Hit]:
        if self._bm25 is None or not self._entries:
            return []
        q_tokens = tokenize_code(query)
        if not q_tokens:
            return []
        q_set = set(q_tokens)

        scores = self._bm25.get_scores(q_tokens)
        scored: list[tuple[int, float]] = []
        for idx, score in enumerate(scores):
            if not (q_set & self._token_sets[idx]) or score <= 0:
                continue
            entry = self._entries[idx]
            if file_path_filter and file_path_filter not in entry["file_path"]:
                continue
            if language_filter and entry.get("language") != language_filter:
                continue
            scored.append((idx, float(score)))

        scored.sort(key=lambda item: item[1], reverse=True)
        return [
            BM25Hit(
                chunk_id=self._entries[idx]["chunk_id"],
                file_path=self._entries[idx]["file_path"],
                symbol_name=self._entries[idx]["symbol_name"],
                score=score,
            )
            for idx, score in scored[:top_k]
        ]

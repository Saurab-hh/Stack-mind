import hashlib
import uuid

from app.services.intelligence.models import FileParseResult, ParsedChunk


def _hash_content(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _deterministic_chunk_id(
    repository_version_id: uuid.UUID,
    file_path: str,
    start_line: int,
    end_line: int,
    content_hash: str,
) -> str:
    raw = f"{repository_version_id}:{file_path}:{start_line}:{end_line}:{content_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def build_structural_chunks(
    repository_version_id: uuid.UUID,
    file_path: str,
    language: str,
    content: str,
    parse_result: FileParseResult,
) -> list[ParsedChunk]:
    """Build AST-aligned structural code chunks with deterministic IDs and deduplication."""
    lines = content.splitlines()
    if not lines:
        return []

    import_names = [imp.module_name for imp in parse_result.imports]
    calls_by_caller: dict[str, list[str]] = {}
    for call in parse_result.calls:
        calls_by_caller.setdefault(call.caller_qualified_name, [])
        if call.callee_name not in calls_by_caller[call.caller_qualified_name]:
            calls_by_caller[call.caller_qualified_name].append(call.callee_name)

    chunks: list[ParsedChunk] = []
    seen_spans: set[tuple[str, int, int, str]] = set()

    def _add_chunk(
        chunk_type: str,
        symbol_name: str | None,
        qualified_name: str | None,
        parent_symbol: str | None,
        start_line: int,
        end_line: int,
        docstring: str | None = None,
    ) -> None:
        s_idx = max(0, start_line - 1)
        e_idx = min(len(lines), end_line)
        snippet = "\n".join(lines[s_idx:e_idx]).strip()
        if not snippet:
            return
        c_hash = _hash_content(snippet)
        dedup_key = (file_path, start_line, end_line, c_hash)
        if dedup_key in seen_spans:
            return
        seen_spans.add(dedup_key)

        chunk_calls = calls_by_caller.get(qualified_name or "", [])
        chunks.append(
            ParsedChunk(
                chunk_id=_deterministic_chunk_id(
                    repository_version_id, file_path, start_line, end_line, c_hash
                ),
                file_path=file_path,
                language=language,
                chunk_type=chunk_type,
                symbol_name=symbol_name,
                qualified_name=qualified_name,
                parent_symbol=parent_symbol,
                start_line=start_line,
                end_line=end_line,
                content=snippet,
                content_hash=c_hash,
                docstring=docstring,
                imports=import_names[:30],
                calls=chunk_calls[:30],
            )
        )

    structural_symbols = [
        sym
        for sym in parse_result.symbols
        if sym.symbol_type in {"function", "method", "class", "interface"}
    ]

    for sym in structural_symbols:
        _add_chunk(
            chunk_type=sym.symbol_type,
            symbol_name=sym.symbol_name,
            qualified_name=sym.qualified_name,
            parent_symbol=sym.parent_symbol,
            start_line=sym.start_line,
            end_line=sym.end_line,
            docstring=sym.docstring,
        )

    # Also add a module-level chunk for imports / top-level logic or non-AST files
    if not structural_symbols:
        # Split large non-AST files into 120-line overlapping windows so retrieval remains accurate
        window = 120
        step = 100
        if len(lines) <= window:
            _add_chunk(
                chunk_type="module",
                symbol_name=None,
                qualified_name=file_path,
                parent_symbol=None,
                start_line=1,
                end_line=len(lines),
            )
        else:
            for start in range(1, len(lines) + 1, step):
                end = min(len(lines), start + window - 1)
                _add_chunk(
                    chunk_type="block",
                    symbol_name=None,
                    qualified_name=f"{file_path}:{start}-{end}",
                    parent_symbol=None,
                    start_line=start,
                    end_line=end,
                )
                if end == len(lines):
                    break
    elif parse_result.imports:
        # Preserve module imports header as a small module chunk if first symbol starts lower
        first_sym_line = min(s.start_line for s in structural_symbols)
        if first_sym_line > 2:
            _add_chunk(
                chunk_type="module",
                symbol_name="__module_header__",
                qualified_name=file_path,
                parent_symbol=None,
                start_line=1,
                end_line=first_sym_line - 1,
            )

    return chunks

from collections import defaultdict
from pathlib import Path

EXTENSION_LANGUAGE_MAP: dict[str, str] = {
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".hpp": "C++",
    ".hxx": "C++",
    ".c": "C",
    ".h": "C",
    ".go": "Go",
    ".rs": "Rust",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".md": "Markdown",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
}

PROGRAMMING_LANGUAGES: frozenset[str] = frozenset(
    {
        "Python",
        "JavaScript",
        "TypeScript",
        "Java",
        "C++",
        "C",
        "Go",
        "Rust",
        "HTML",
        "CSS",
    }
)


def detect_language(file_path: str, content: str | None = None) -> str | None:
    """Detect language from file extension and optional content heuristics."""
    suffix = Path(file_path).suffix.lower()
    lang = EXTENSION_LANGUAGE_MAP.get(suffix)

    if suffix == ".h" and content:
        cpp_markers = ("class ", "namespace ", "template<", "std::", "#include <iostream>")
        if any(marker in content for marker in cpp_markers):
            return "C++"

    if lang is None and content:
        first_line = content.splitlines()[0] if content else ""
        if first_line.startswith("#!") and "python" in first_line.lower():
            return "Python"
        if first_line.startswith("#!") and "node" in first_line.lower():
            return "JavaScript"

    return lang


def compute_language_stats(
    files: list[tuple[str, int]],
) -> tuple[str | None, dict[str, dict[str, float | int]]]:
    """Compute language distribution stats and primary programming language.

    Args:
        files: List of (language, size_bytes) tuples.
    """
    counts: dict[str, int] = defaultdict(int)
    sizes: dict[str, int] = defaultdict(int)
    total_bytes = 0

    for lang, size_bytes in files:
        counts[lang] += 1
        sizes[lang] += size_bytes
        total_bytes += size_bytes

    stats: dict[str, dict[str, float | int]] = {}
    for lang, count in sorted(counts.items(), key=lambda item: sizes[item[0]], reverse=True):
        pct = round((sizes[lang] / total_bytes) * 100, 2) if total_bytes > 0 else 0.0
        stats[lang] = {
            "files": count,
            "bytes": sizes[lang],
            "pct": pct,
        }

    primary_language: str | None = None
    for lang in stats:
        if lang in PROGRAMMING_LANGUAGES:
            primary_language = lang
            break
    if primary_language is None and stats:
        primary_language = next(iter(stats))

    return primary_language, stats

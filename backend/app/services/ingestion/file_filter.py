import os
from dataclasses import dataclass
from pathlib import Path

import pathspec

from app.services.ingestion.language_detector import detect_language

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        "node_modules",
        ".venv",
        "venv",
        "env",
        "__pycache__",
        "dist",
        "build",
        "coverage",
        "vendor",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        ".next",
        ".nuxt",
        "target",
        "out",
    }
)

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".pyi",
        ".js",
        ".mjs",
        ".cjs",
        ".jsx",
        ".ts",
        ".tsx",
        ".java",
        ".go",
        ".rs",
        ".cpp",
        ".cc",
        ".cxx",
        ".c",
        ".h",
        ".hpp",
        ".hxx",
        ".html",
        ".htm",
        ".css",
        ".md",
        ".json",
        ".yaml",
        ".yml",
        ".toml",
    }
)

BINARY_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".pyc",
        ".pyo",
        ".so",
        ".dll",
        ".dylib",
        ".exe",
        ".bin",
        ".o",
        ".a",
        ".class",
        ".jar",
        ".war",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".ico",
        ".svg",
        ".pdf",
        ".zip",
        ".tar",
        ".gz",
        ".bz2",
        ".7z",
        ".woff",
        ".woff2",
        ".ttf",
        ".eot",
        ".mp3",
        ".mp4",
        ".sqlite",
        ".db",
    }
)

GENERATED_FILENAMES: frozenset[str] = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "poetry.lock",
        "uv.lock",
        "cargo.lock",
        "pipfile.lock",
    }
)

SENSITIVE_EXACT_NAMES: frozenset[str] = frozenset(
    {
        ".env",
        ".env.local",
        ".env.development",
        ".env.production",
        ".env.staging",
        ".env.test",
        ".npmrc",
        ".pypirc",
        ".netrc",
        ".htpasswd",
        "credentials.json",
        "secrets.json",
        "secrets.yaml",
        "secrets.yml",
        "id_rsa",
        "id_ed25519",
        "id_ecdsa",
    }
)

SENSITIVE_EXTENSIONS: frozenset[str] = frozenset(
    {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".crt"}
)

ALLOWED_ENV_TEMPLATES: frozenset[str] = frozenset({".env.example", ".env.sample", ".env.template"})


@dataclass(frozen=True)
class FilteredFile:
    relative_path: str
    language: str
    size_bytes: int
    line_count: int
    content: str


@dataclass(frozen=True)
class FilterResult:
    total_scanned: int
    retained_files: list[FilteredFile]
    ignored_count: int


def is_sensitive_filename(rel_path: str) -> bool:
    """Return True if filename or path indicates environment secrets or credentials."""
    name = Path(rel_path).name.lower()
    if name in ALLOWED_ENV_TEMPLATES:
        return False
    if name in SENSITIVE_EXACT_NAMES:
        return True
    if name.startswith(".env."):
        return True
    if Path(name).suffix in SENSITIVE_EXTENSIONS:
        return True
    if "secret" in name and Path(name).suffix in {".json", ".yaml", ".yml", ".toml", ".env"}:
        return True
    return False


def is_generated_or_binary(rel_path: str) -> bool:
    """Return True if file extension or name indicates binary or generated lockfile/bundle."""
    lower_name = Path(rel_path).name.lower()
    if lower_name in GENERATED_FILENAMES:
        return True
    if lower_name.endswith(".min.js") or lower_name.endswith(".min.css"):
        return True
    if Path(lower_name).suffix in BINARY_EXTENSIONS:
        return True
    return False


def load_gitignore_spec(repo_root: Path) -> pathspec.PathSpec | None:
    """Load root .gitignore patterns if present."""
    gitignore_path = repo_root / ".gitignore"
    if not gitignore_path.is_file():
        return None
    try:
        lines = gitignore_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        return pathspec.GitIgnoreSpec.from_lines(lines)
    except OSError:
        return None


def scan_and_filter_repository(
    repo_root: Path,
    max_file_size_kb: int = 512,
    max_repo_size_mb: int = 200,
) -> FilterResult:
    """Scan cloned repository safely, apply filtering rules, and extract UTF-8 source files."""
    resolved_root = repo_root.resolve()
    gitignore_spec = load_gitignore_spec(resolved_root)
    max_file_bytes = max_file_size_kb * 1024
    max_repo_bytes = max_repo_size_mb * 1024 * 1024

    total_scanned = 0
    cumulative_bytes = 0
    retained: list[FilteredFile] = []

    for current_dir, dirnames, filenames in os.walk(resolved_root, followlinks=False):
        dirnames[:] = sorted(
            d
            for d in dirnames
            if d not in IGNORED_DIRS and not (Path(current_dir) / d).is_symlink()
        )
        for filename in sorted(filenames):
            full_path = Path(current_dir) / filename
            if full_path.is_symlink():
                continue

            resolved_file = full_path.resolve()
            try:
                rel_path = resolved_file.relative_to(resolved_root).as_posix()
            except ValueError:
                continue

            total_scanned += 1

            if gitignore_spec is not None and gitignore_spec.match_file(rel_path):
                continue
            if is_sensitive_filename(rel_path) or is_generated_or_binary(rel_path):
                continue

            suffix = resolved_file.suffix.lower()
            if suffix not in SUPPORTED_EXTENSIONS:
                continue

            try:
                size_bytes = resolved_file.stat().st_size
            except OSError:
                continue

            if size_bytes == 0 or size_bytes > max_file_bytes:
                continue
            if cumulative_bytes + size_bytes > max_repo_bytes:
                raise ValueError(
                    f"Repository exceeds configured maximum supported size of "
                    f"{max_repo_size_mb} MB."
                )

            try:
                raw_bytes = resolved_file.read_bytes()
            except OSError:
                continue

            if b"\x00" in raw_bytes:
                continue

            try:
                content = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                continue

            language = detect_language(rel_path, content)
            if language is None:
                continue

            cumulative_bytes += size_bytes
            line_count = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
            retained.append(
                FilteredFile(
                    relative_path=rel_path,
                    language=language,
                    size_bytes=size_bytes,
                    line_count=line_count,
                    content=content,
                )
            )

    return FilterResult(
        total_scanned=total_scanned,
        retained_files=retained,
        ignored_count=max(0, total_scanned - len(retained)),
    )

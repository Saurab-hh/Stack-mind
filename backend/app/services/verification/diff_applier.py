import os
import subprocess
from pathlib import Path


class DiffApplicationError(ValueError):
    """Raised when a staged file path or unified diff fails safety or apply checks."""


def validate_relative_path(raw_path: str, workspace_root: Path) -> Path:
    """Resolve a repository-relative path and reject traversal or .git writes."""
    cleaned = raw_path.strip().replace("\\", "/")
    if not cleaned:
        raise DiffApplicationError("Empty file path is not allowed.")
    if cleaned.startswith("/"):
        raise DiffApplicationError(f"Absolute path rejected: {raw_path}")

    parts = [part for part in cleaned.split("/") if part]
    if not parts or ".." in parts or ".git" in parts:
        raise DiffApplicationError(f"Unsafe path traversal rejected: {raw_path}")

    root_resolved = workspace_root.resolve()
    target = (root_resolved / cleaned).resolve()
    if not target.is_relative_to(root_resolved):
        raise DiffApplicationError(f"Path escapes sandbox workspace: {raw_path}")
    return target


def validate_unified_diff_headers(diff_text: str) -> list[str]:
    """Ensure every diff header only references safe repository-relative paths."""
    touched: list[str] = []
    for line in diff_text.splitlines():
        if line.startswith("--- ") or line.startswith("+++ "):
            raw_path = line[4:].strip().split("\t")[0]
            if raw_path in {"/dev/null", "dev/null"}:
                continue
            if raw_path.startswith("a/") or raw_path.startswith("b/"):
                raw_path = raw_path[2:]
            cleaned = raw_path.strip().replace("\\", "/")
            parts = [p for p in cleaned.split("/") if p]
            if not cleaned or cleaned.startswith("/") or ".." in parts or ".git" in parts:
                raise DiffApplicationError(f"Unsafe path detected in diff header: {raw_path}")
            if cleaned not in touched:
                touched.append(cleaned)
    if not touched:
        raise DiffApplicationError("Unified diff contains no valid file headers.")
    return touched


def stage_repository_snapshot(
    workspace_dir: Path,
    files: list[tuple[str, str]],
    extra_files: list[tuple[str, str]] | None = None,
) -> None:
    """Materialize repository files inside an isolated temporary directory."""
    for rel_path, content in files:
        dest = validate_relative_path(rel_path, workspace_dir)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        os.chmod(dest, 0o644)

    for rel_path, content in extra_files or []:
        dest = validate_relative_path(rel_path, workspace_dir)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        os.chmod(dest, 0o644)

    # Ensure container UID 1000:1000 can traverse all staged directories read-only.
    for root, dirs, _ in os.walk(workspace_dir):
        os.chmod(root, 0o755)
        for d in dirs:
            os.chmod(Path(root) / d, 0o755)


def apply_unified_diff(workspace_dir: Path, unified_diff: str) -> list[str]:
    """Validate and apply a unified diff inside a temporary repository copy via git apply."""
    touched = validate_unified_diff_headers(unified_diff)
    normalized = unified_diff.replace("\r\n", "\n")
    if not normalized.endswith("\n"):
        normalized += "\n"

    # Initialize a throwaway git repo so `git apply` works cleanly on staged snapshots.
    init_res = subprocess.run(
        ["git", "init", "-q"],
        cwd=str(workspace_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    if init_res.returncode != 0:
        raise DiffApplicationError(
            f"Failed to initialize temporary patch workspace: {init_res.stderr.strip()}"
        )

    apply_res = subprocess.run(
        ["git", "apply", "--whitespace=nowarn", "-"],
        cwd=str(workspace_dir),
        input=normalized,
        capture_output=True,
        text=True,
        check=False,
    )
    if apply_res.returncode != 0:
        detail = apply_res.stderr.strip() or apply_res.stdout.strip() or "git apply failed"
        raise DiffApplicationError(f"Failed to apply proposed patch: {detail}")

    for rel_path in touched:
        dest = validate_relative_path(rel_path, workspace_dir)
        if dest.exists():
            os.chmod(dest, 0o644)
    return touched

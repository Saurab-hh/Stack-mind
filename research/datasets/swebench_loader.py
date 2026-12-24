"""Reproducible SWE-bench Lite dataset loader and patch ground-truth extractor."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

import httpx

_DIFF_FILE_RE = re.compile(r"^(?:---|\+\+\+)\s+(?:a/|b/)?([^\t\n]+)", re.MULTILINE)
HF_SWEBENCH_LITE_URL = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=princeton-nlp%2FSWE-bench_Lite&config=default&split=test&offset=0&length=50"
)


@dataclass(frozen=True)
class BenchmarkIssue:
    instance_id: str
    repo: str
    base_commit: str
    problem_statement: str
    ground_truth_files: list[str]
    notes: str = ""


def extract_modified_files_from_patch(patch_text: str) -> list[str]:
    """Extract unique repository-relative file paths modified by a unified git patch."""
    files: list[str] = []
    for raw in _DIFF_FILE_RE.findall(patch_text):
        cleaned = raw.strip()
        if cleaned in {"/dev/null", "dev/null"} or not cleaned:
            continue
        if cleaned not in files:
            files.append(cleaned)
    return files


def load_local_benchmark(path: Path) -> list[BenchmarkIssue]:
    """Load a curated JSON benchmark file of repository-level localization issues."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    issues: list[BenchmarkIssue] = []
    for item in raw:
        gt_files = item.get("ground_truth_files")
        if not gt_files and item.get("patch"):
            gt_files = extract_modified_files_from_patch(item["patch"])
        issues.append(
            BenchmarkIssue(
                instance_id=item["instance_id"],
                repo=item["repo"],
                base_commit=item["base_commit"],
                problem_statement=item["problem_statement"],
                ground_truth_files=list(gt_files or []),
                notes=item.get("notes", ""),
            )
        )
    return issues


def fetch_swebench_lite_subset(limit: int = 30, timeout: float = 20.0) -> list[BenchmarkIssue]:
    """Fetch a reproducible SWE-bench Lite slice from HuggingFace Datasets Server."""
    url = (
        "https://datasets-server.huggingface.co/rows"
        f"?dataset=princeton-nlp%2FSWE-bench_Lite&config=default&split=test&offset=0&length={limit}"
    )
    resp = httpx.get(url, timeout=timeout)
    resp.raise_for_status()
    rows = resp.json().get("rows", [])
    issues: list[BenchmarkIssue] = []
    for entry in rows:
        row = entry.get("row", {})
        issues.append(
            BenchmarkIssue(
                instance_id=row["instance_id"],
                repo=row["repo"],
                base_commit=row["base_commit"],
                problem_statement=row["problem_statement"],
                ground_truth_files=extract_modified_files_from_patch(row.get("patch", "")),
                notes="princeton-nlp/SWE-bench_Lite",
            )
        )
    return issues

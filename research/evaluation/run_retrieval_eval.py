"""Reproducible Stage-1 Retrieval Evaluation (Vector vs BM25+Vector vs Dependency-Aware Hybrid).

Runs deterministically with zero LLM calls against an indexed StackMind repository.
Usage:
  cd backend && .venv/bin/python ../research/evaluation/run_retrieval_eval.py
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal  # noqa: E402
from app.models.repository import Repository, RepositoryVersion  # noqa: E402
from app.services.rag.retriever import HybridRetriever, RetrievalMode  # noqa: E402
from research.datasets.swebench_loader import load_local_benchmark  # noqa: E402
from research.evaluation.metrics import (  # noqa: E402
    deduplicate_ranked_files,
    mean_reciprocal_rank,
    precision_at_k,
    recall_at_k,
)

MODES: tuple[RetrievalMode, ...] = ("vector", "bm25_vector", "dependency_hybrid")


def run_evaluation(
    dataset_path: Path,
    output_json_path: Path,
    output_md_path: Path,
    top_k: int = 10,
) -> dict:
    issues = load_local_benchmark(dataset_path)
    if not issues:
        raise RuntimeError(f"No issues found in dataset: {dataset_path}")

    target_repo_name = issues[0].repo
    settings = get_settings()
    retriever = HybridRetriever()

    with SessionLocal() as db:
        repo = db.scalar(select(Repository).where(Repository.full_name == target_repo_name))
        if repo is None:
            raise RuntimeError(
                f"Repository '{target_repo_name}' is not ingested in PostgreSQL."
            )
        version = db.scalar(
            select(RepositoryVersion)
            .where(
                RepositoryVersion.repository_id == repo.id,
                RepositoryVersion.index_status == "COMPLETED",
            )
            .order_by(RepositoryVersion.created_at.desc())
        )
        if version is None:
            raise RuntimeError(
                f"Repository '{target_repo_name}' has no COMPLETED indexed version."
            )

        systems_summary: dict[str, dict] = {}
        per_instance_records: list[dict] = []

        for mode in MODES:
            preds: list[list[str]] = []
            gts: list[set[str]] = []
            p5_list: list[float] = []
            r5_list: list[float] = []
            p10_list: list[float] = []
            r10_list: list[float] = []
            latencies: list[float] = []

            for issue in issues:
                bundle = retriever.retrieve(
                    db=db,
                    repository_id=repo.id,
                    version=version,
                    query=issue.problem_statement,
                    mode=mode,
                    top_k=top_k,
                )
                ranked_files = deduplicate_ranked_files([item.file_path for item in bundle.results])
                gt_set = set(issue.ground_truth_files)

                p5 = precision_at_k(ranked_files, gt_set, 5)
                r5 = recall_at_k(ranked_files, gt_set, 5)
                p10 = precision_at_k(ranked_files, gt_set, 10)
                r10 = recall_at_k(ranked_files, gt_set, 10)

                preds.append(ranked_files)
                gts.append(gt_set)
                p5_list.append(p5)
                r5_list.append(r5)
                p10_list.append(p10)
                r10_list.append(r10)
                latencies.append(bundle.latency_ms)

                per_instance_records.append(
                    {
                        "instance_id": issue.instance_id,
                        "mode": mode,
                        "ground_truth_files": issue.ground_truth_files,
                        "retrieved_files": ranked_files[:top_k],
                        "precision_at_5": round(p5, 4),
                        "recall_at_5": round(r5, 4),
                        "precision_at_10": round(p10, 4),
                        "recall_at_10": round(r10, 4),
                        "latency_ms": round(bundle.latency_ms, 2),
                    }
                )

            n = len(issues)
            systems_summary[mode] = {
                "precision_at_5": round(sum(p5_list) / n, 4),
                "recall_at_5": round(sum(r5_list) / n, 4),
                "precision_at_10": round(sum(p10_list) / n, 4),
                "recall_at_10": round(sum(r10_list) / n, 4),
                "mrr": round(mean_reciprocal_rank(preds, gts), 4),
                "avg_latency_ms": round(sum(latencies) / n, 2),
            }

        report = {
            "experiment_name": "StackMind Stage-1 Retrieval Benchmark",
            "generated_at": datetime.now(UTC).isoformat(),
            "repository": repo.full_name,
            "commit_sha": version.commit_sha,
            "embedding_provider": settings.EMBEDDING_PROVIDER,
            "embedding_model": settings.LOCAL_EMBEDDING_MODEL
            if settings.EMBEDDING_PROVIDER == "local"
            else settings.GEMINI_EMBEDDING_MODEL,
            "top_k": top_k,
            "dep_hops": settings.RETRIEVAL_DEP_HOPS,
            "rrf_k": settings.RETRIEVAL_RRF_K,
            "num_queries": len(issues),
            "dataset": str(dataset_path.relative_to(ROOT_DIR)),
            "systems": systems_summary,
            "per_instance": per_instance_records,
        }

    output_json_path.parent.mkdir(parents=True, exist_ok=True)
    output_json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_lines = [
        "# StackMind — Stage-1 Retrieval Evaluation Report",
        "",
        f"- **Repository:** `{report['repository']}` (`{report['commit_sha'][:10]}`)",
        f"- **Embedding Provider:** `{report['embedding_provider']}` (`{report['embedding_model']}`)",
        f"- **Queries:** `{report['num_queries']}` (`{report['dataset']}`)",
        f"- **Config:** `top_k={top_k}`, `rrf_k={report['rrf_k']}`, `dep_hops={report['dep_hops']}`",
        "",
        "| System | Precision@5 | Recall@5 | Precision@10 | Recall@10 | MRR | Avg Latency (ms) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for mode in MODES:
        m = systems_summary[mode]
        md_lines.append(
            f"| `{mode}` | {m['precision_at_5']:.4f} | {m['recall_at_5']:.4f} | "
            f"{m['precision_at_10']:.4f} | {m['recall_at_10']:.4f} | "
            f"{m['mrr']:.4f} | {m['avg_latency_ms']:.2f} |"
        )
    output_md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    result = run_evaluation(
        dataset_path=ROOT_DIR / "research" / "datasets" / "markupsafe_issues.json",
        output_json_path=ROOT_DIR / "research" / "results" / "retrieval_eval_results.json",
        output_md_path=ROOT_DIR / "research" / "results" / "RETRIEVAL_EVAL_REPORT.md",
    )
    print(json.dumps(result["systems"], indent=2))

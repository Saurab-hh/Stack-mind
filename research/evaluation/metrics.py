"""Deterministic retrieval and localization evaluation metrics."""

from collections.abc import Sequence


def deduplicate_ranked_files(retrieved_paths: Sequence[str]) -> list[str]:
    """Preserve rank order while deduplicating file paths."""
    seen: set[str] = set()
    ordered: list[str] = []
    for fp in retrieved_paths:
        if fp not in seen:
            seen.add(fp)
            ordered.append(fp)
    return ordered


def precision_at_k(retrieved_files: Sequence[str], ground_truth_files: set[str], k: int) -> float:
    """Fraction of top-K unique retrieved files that belong to ground truth."""
    if k <= 0:
        return 0.0
    top_k = deduplicate_ranked_files(retrieved_files)[:k]
    if not top_k:
        return 0.0
    hits = sum(1 for fp in top_k if fp in ground_truth_files)
    return hits / len(top_k)


def recall_at_k(retrieved_files: Sequence[str], ground_truth_files: set[str], k: int) -> float:
    """Fraction of ground-truth files recovered within top-K unique retrieved files."""
    if not ground_truth_files or k <= 0:
        return 0.0
    top_k = set(deduplicate_ranked_files(retrieved_files)[:k])
    hits = sum(1 for fp in ground_truth_files if fp in top_k)
    return hits / len(ground_truth_files)


def reciprocal_rank(retrieved_files: Sequence[str], ground_truth_files: set[str]) -> float:
    """Reciprocal rank (1/rank) of the first ground-truth file in ranked predictions."""
    if not ground_truth_files:
        return 0.0
    for idx, fp in enumerate(deduplicate_ranked_files(retrieved_files), start=1):
        if fp in ground_truth_files:
            return 1.0 / idx
    return 0.0


def mean_reciprocal_rank(
    predictions: Sequence[Sequence[str]],
    ground_truths: Sequence[set[str]],
) -> float:
    """Compute Mean Reciprocal Rank (MRR) across a benchmark query set."""
    if not predictions or len(predictions) != len(ground_truths):
        return 0.0
    total = sum(reciprocal_rank(pred, gt) for pred, gt in zip(predictions, ground_truths, strict=True))
    return total / len(predictions)

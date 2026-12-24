import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from research.datasets.swebench_loader import extract_modified_files_from_patch  # noqa: E402
from research.evaluation.metrics import (  # noqa: E402
    mean_reciprocal_rank,
    precision_at_k,
    recall_at_k,
)


def test_retrieval_metrics_precision_recall_and_mrr() -> None:
    retrieved = ["a.py", "a.py", "b.py", "c.py", "d.py"]
    gt = {"b.py", "e.py"}

    # Deduplicated top-3 unique files: ["a.py", "b.py", "c.py"]
    assert round(precision_at_k(retrieved, gt, 3), 4) == round(1 / 3, 4)
    assert round(recall_at_k(retrieved, gt, 3), 4) == 0.5
    # First hit is at rank 2 -> RR = 0.5; second query has rank 1 -> MRR = 0.75
    assert round(mean_reciprocal_rank([retrieved, ["b.py"]], [gt, {"b.py"}]), 4) == 0.75


def test_extract_modified_files_from_patch() -> None:
    patch = (
        "diff --git a/src/foo.py b/src/foo.py\n"
        "--- a/src/foo.py\n"
        "+++ b/src/foo.py\n"
        "@@ -1 +1 @@\n"
        "-x = 1\n"
        "+x = 2\n"
        "--- /dev/null\n"
        "+++ b/tests/test_foo.py\n"
    )
    assert extract_modified_files_from_patch(patch) == ["src/foo.py", "tests/test_foo.py"]

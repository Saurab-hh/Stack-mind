# StackMind — Stage-1 Retrieval Evaluation Report

- **Repository:** `pallets/markupsafe` (`4e111271b1`)
- **Embedding Provider:** `local` (`BAAI/bge-small-en-v1.5`)
- **Queries:** `8` (`research/datasets/markupsafe_issues.json`)
- **Config:** `top_k=10`, `rrf_k=60`, `dep_hops=1`

| System | Precision@5 | Recall@5 | Precision@10 | Recall@10 | MRR | Avg Latency (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `vector` | 0.4083 | 0.8125 | 0.3929 | 0.8125 | 0.9375 | 158.33 |
| `bm25_vector` | 0.4208 | 0.8125 | 0.4244 | 0.8750 | 0.8542 | 24.07 |
| `dependency_hybrid` | 0.6958 | 0.7500 | 0.7024 | 0.8125 | 0.8542 | 24.58 |

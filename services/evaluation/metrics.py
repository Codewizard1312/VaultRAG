"""Standard information retrieval and security evaluation metrics."""
from __future__ import annotations

import math
from typing import Sequence


def recall_at_k(retrieved_ids: Sequence[str], expected_ids: Sequence[str], k: int) -> float:
    if not expected_ids:
        return 1.0
    exp_set = set(expected_ids)
    top = list(dict.fromkeys(retrieved_ids))[:k]
    return len(exp_set & set(top)) / len(exp_set)


def precision_at_k(retrieved_ids: Sequence[str], expected_ids: Sequence[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top = list(dict.fromkeys(retrieved_ids))[:k]
    if not top:
        return 0.0
    return len(set(expected_ids) & set(top)) / len(top)


def reciprocal_rank(retrieved_ids: Sequence[str], expected_ids: Sequence[str]) -> float:
    exp_set = set(expected_ids)
    if not exp_set:
        return 0.0
    deduped = list(dict.fromkeys(retrieved_ids))
    for rank, rid in enumerate(deduped, start=1):
        if rid in exp_set:
            return 1.0 / rank
    return 0.0


def dcg_at_k(retrieved_ids: Sequence[str], expected_ids: Sequence[str], k: int) -> float:
    exp_set = set(expected_ids)
    deduped = list(dict.fromkeys(retrieved_ids))[:k]
    score = 0.0
    for idx, rid in enumerate(deduped):
        rel = 1.0 if rid in exp_set else 0.0
        if rel > 0:
            score += rel / math.log2(idx + 2)
    return score


def ndcg_at_k(retrieved_ids: Sequence[str], expected_ids: Sequence[str], k: int) -> float:
    if not expected_ids:
        return 1.0
    ideal_len = min(k, len(set(expected_ids)))
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_len))
    if idcg == 0.0:
        return 0.0
    return dcg_at_k(retrieved_ids, expected_ids, k) / idcg


def summarize_latencies(latencies_ms: Sequence[float]) -> dict[str, float]:
    if not latencies_ms:
        return {"mean_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "max_ms": 0.0}
    vals = sorted(float(x) for x in latencies_ms)
    n = len(vals)
    p50 = vals[min(n - 1, int(round(0.50 * (n - 1))))]
    p95 = vals[min(n - 1, int(round(0.95 * (n - 1))))]
    return {
        "mean_ms": round(sum(vals) / n, 2),
        "p50_ms": round(p50, 2),
        "p95_ms": round(p95, 2),
        "max_ms": round(vals[-1], 2),
    }

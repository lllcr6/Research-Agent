from __future__ import annotations


def normalized_score(passed_checks: int, total_checks: int) -> float:
    if total_checks <= 0:
        return 0.0
    bounded_passed = min(max(passed_checks, 0), total_checks)
    return bounded_passed / total_checks


def summarize_scores(scores: list[float]) -> dict[str, float]:
    if not scores:
        return {"avg": 0.0, "max": 0.0, "min": 0.0}
    return {
        "avg": sum(scores) / len(scores),
        "max": max(scores),
        "min": min(scores),
    }

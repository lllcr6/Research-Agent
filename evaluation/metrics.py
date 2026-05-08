from __future__ import annotations

import math

def pass_at_k(trials: list[bool], k: int) -> float:
    """Estimate pass@k from n samples with c successes.

    Uses the standard HumanEval-style estimator:

        pass@k = 1 - C(n - c, k) / C(n, k)

    where n is the number of trials and c is the number of successful trials.
    """
    if k <= 0:
        raise ValueError("k must be positive")
    if not trials:
        return 0.0
    n = len(trials)
    c = sum(1 for trial in trials if trial)
    if c == 0:
        return 0.0
    if k > n:
        k = n
    if n - c < k:
        return 1.0
    return 1.0 - (math.comb(n - c, k) / math.comb(n, k))

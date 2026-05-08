from __future__ import annotations

from dataclasses import dataclass
import sys

try:
    from tqdm.auto import tqdm
except Exception:  # pragma: no cover - fallback used only when tqdm is unavailable.
    tqdm = None  # type: ignore[assignment]


@dataclass
class EvaluationProgress:
    total: int
    enabled: bool = True

    def __post_init__(self) -> None:
        self._count = 0
        self._bar = None
        if self.enabled and tqdm is not None:
            self._bar = tqdm(total=self.total, desc="Evaluation", unit="scenario", dynamic_ncols=True)

    def update(self, description: str) -> None:
        self._count += 1
        if self._bar is not None:
            self._bar.set_postfix_str(description)
            self._bar.update(1)
            return
        if self.enabled:
            print(f"[{self._count}/{self.total}] {description}", file=sys.stderr)

    def close(self) -> None:
        if self._bar is not None:
            self._bar.close()

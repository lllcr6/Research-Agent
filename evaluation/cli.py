from __future__ import annotations

import argparse
import json
from pathlib import Path

from paper_research.config import resolve_model_name

from .models import VariantSpec
from .runner import evaluate_all


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the full paper-research evaluation suite in one command")
    parser.add_argument("--output", default="evaluation/report.json", help="Single combined JSON report path")
    parser.add_argument(
        "--artifacts-dir",
        default="evaluation/artifacts",
        help="Directory for per-scenario run artifacts and intermediate suite reports",
    )
    parser.add_argument("--model", default=None, help="Optional model override for all evaluation scenarios")
    parser.add_argument("--variant", action="append", dest="variants", help="Variant label to compare")
    parser.add_argument("--trials", type=int, default=1, help="How many times to run each scenario per variant")
    parser.add_argument(
        "--bibliography",
        default=None,
        help="Optional bibliography path used by grounding scenarios when applicable",
    )
    parser.add_argument("--max-turns", type=int, default=20, help="Max turns for each grounding scenario run")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    model_name = resolve_model_name(args.model)
    variants = [
        VariantSpec(name=name, model=model_name, tool_profile="real-model")
        for name in (args.variants or ["baseline"])
    ]
    report = evaluate_all(
        variants,
        trials=args.trials,
        artifacts_dir=Path(args.artifacts_dir),
        output_path=Path(args.output),
        bibliography_path=Path(args.bibliography).expanduser() if args.bibliography else None,
        max_turns=args.max_turns,
    )
    print(json.dumps(report, indent=2, sort_keys=True))

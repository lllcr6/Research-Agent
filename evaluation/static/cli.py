from __future__ import annotations

import argparse
from pathlib import Path

from ..models import VariantSpec
from paper_research.config import resolve_model_name
from .runner import evaluate_suite


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the fixture-backed static evaluation suite")
    parser.add_argument("--output-dir", default="evaluation/runs", help="Directory for JSON artifacts")
    parser.add_argument("--trials", type=int, default=1, help="How many times to run each scenario per variant")
    parser.add_argument("--variant", action="append", dest="variants", help="Variant label to compare.")
    parser.add_argument("--model", default=None, help="Optional model override for real model decisions on the fixture corpus")
    parser.add_argument(
        "--fixture-policy",
        action="store_true",
        help="Use the legacy scripted fixture policy instead of a real model",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    model_name = "fixture-model" if args.fixture_policy else resolve_model_name(args.model)
    tool_profile = "fixture-policy" if args.fixture_policy else "real-model"
    variants = [
        VariantSpec(name=name, model=model_name, tool_profile=tool_profile)
        for name in (args.variants or ["baseline"])
    ]
    report = evaluate_suite(variants, trials=args.trials, output_dir=Path(args.output_dir))
    print(report["variants"])

from __future__ import annotations

import argparse
import json
from pathlib import Path

from paper_research.config import resolve_model_name

from .models import VariantSpec
from .runner import evaluate_all


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the full paper-research evaluation suite in one command")
    parser.add_argument(
        "--backend",
        choices=["openai", "ollama"],
        default=None,
        help="Model backend override",
    )
    parser.add_argument(
        "--backend-url",
        default=None,
        help="Backend base URL override (used for either backend, otherwise falls back to .env)",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="Backend API key override (primarily for OpenAI-compatible backends)",
    )
    parser.add_argument(
        "--artifacts-dir",
        default="evaluation/artifacts",
        help="Directory for per-scenario run artifacts and intermediate suite reports",
    )
    parser.add_argument("--model", default=None, help="Optional model override for all evaluation scenarios")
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
    model_name = resolve_model_name(args.model, backend=args.backend)
    summary = evaluate_all(
        VariantSpec(name="baseline", model=model_name, tool_profile="real-model"),
        trials=args.trials,
        artifacts_dir=Path(args.artifacts_dir),
        bibliography_path=Path(args.bibliography).expanduser() if args.bibliography else None,
        max_turns=args.max_turns,
        backend=args.backend,
        backend_url=args.backend_url,
        api_key=args.api_key,
    )
    print(json.dumps(summary, indent=2, sort_keys=True))

from __future__ import annotations

import argparse

from .web_api import run_web_app


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Launch the Paper Research browser app")
    parser.add_argument("--host", default="127.0.0.1", help="Host for the browser UI server")
    parser.add_argument("--port", type=int, default=8000, help="Port for the browser UI server")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    run_web_app(host=args.host, port=args.port, open_browser=True)

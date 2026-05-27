from __future__ import annotations

import argparse
import os
import subprocess
import traceback
from pathlib import Path


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Launch the Paper Research browser app")
    parser.add_argument("--host", default="127.0.0.1", help="Host for the browser UI server")
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Port for the browser UI server (0 picks a free port automatically)",
    )
    return parser


def main() -> None:
    try:
        _write_startup_marker("launcher entered")
        from paper_research.web_api import run_web_app

        args = build_arg_parser().parse_args()
        _write_startup_marker(f"parsed args: host={args.host} port={args.port}")
        run_web_app(host=args.host, port=args.port, open_browser=True)
        _write_startup_marker("run_web_app returned normally")
    except Exception as exc:  # noqa: BLE001
        _report_startup_failure(exc)
        raise


def _startup_log_path() -> Path:
    log_dir = Path.home() / "Library" / "Logs" / "Paper Research Agent"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / "startup.log"


def _write_startup_marker(message: str) -> None:
    log_path = _startup_log_path()
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"{message}\n")


def _show_startup_failure_alert(message: str) -> None:
    script = (
        'display alert "Paper Research Agent failed to start" '
        f'message "{message}" as critical'
    )
    try:
        subprocess.run(["osascript", "-e", script], check=False)
    except Exception:
        pass


def _report_startup_failure(exc: Exception) -> None:
    log_path = _startup_log_path()
    details = traceback.format_exc()
    log_path.write_text(details, encoding="utf-8")
    short_message = str(exc).replace('"', "'")
    _show_startup_failure_alert(
        f"Startup failed. The error log was written to {os.fspath(log_path)}. "
        f"Error: {short_message}"
    )


if __name__ == "__main__":
    main()

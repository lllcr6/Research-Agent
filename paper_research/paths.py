from __future__ import annotations

import os
import sys
from pathlib import Path


APP_DIR_NAME = "paper-research-agent"
SESSION_STORAGE_DIR_NAME = "agent_sessions"


def _first_env(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return None


def get_app_data_dir() -> Path:
    override = _first_env("PAPER_RESEARCH_DATA_DIR", "PAPER_RESEARCH_APP_DIR")
    if override:
        return Path(override).expanduser()

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME

    if os.name == "nt":
        base_dir = _first_env("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base_dir).expanduser() / APP_DIR_NAME

    xdg_data_home = _first_env("XDG_DATA_HOME")
    if xdg_data_home:
        return Path(xdg_data_home).expanduser() / APP_DIR_NAME

    return Path.home() / ".local" / "share" / APP_DIR_NAME


def get_session_storage_dir() -> Path:
    return get_app_data_dir() / SESSION_STORAGE_DIR_NAME


def get_web_assets_dir() -> Path:
    package_web_dir = Path(__file__).resolve().parent / "web"
    if package_web_dir.exists():
        return package_web_dir

    source_web_dir = Path(__file__).resolve().parents[1] / "web"
    if source_web_dir.exists():
        return source_web_dir

    raise FileNotFoundError("Could not locate bundled web assets.")

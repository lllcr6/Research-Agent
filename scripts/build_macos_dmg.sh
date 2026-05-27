#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_NAME="Paper Research Agent"
DIST_DIR="$PROJECT_ROOT/dist"
BUILD_DIR="$PROJECT_ROOT/build/macos"
STAGING_DIR="$BUILD_DIR/dmg-staging"
APP_BUNDLE="$DIST_DIR/$APP_NAME.app"
DMG_PATH="$DIST_DIR/$APP_NAME.dmg"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This build script is for macOS only." >&2
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 is required to build the macOS app." >&2
  exit 1
fi

if ! python3 -m PyInstaller --version >/dev/null 2>&1; then
  cat >&2 <<'EOF'
PyInstaller is not installed.
Install PyInstaller first:
  python3 -m pip install --upgrade pyinstaller
EOF
  exit 1
fi

mkdir -p "$DIST_DIR" "$BUILD_DIR"
rm -rf "$APP_BUNDLE" "$DMG_PATH" "$STAGING_DIR"

python3 -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name "$APP_NAME" \
  --distpath "$DIST_DIR" \
  --workpath "$BUILD_DIR/pyinstaller-work" \
  --specpath "$BUILD_DIR" \
  --add-data "$PROJECT_ROOT/paper_research/web:paper_research/web" \
  "$PROJECT_ROOT/paper_research/launcher.py"

AGENTS_PROMPTS_DIR="$(python3 - <<'PY'
from pathlib import Path
import agents

print(Path(agents.__file__).resolve().parent / "sandbox" / "memory" / "prompts")
PY
)"

mkdir -p "$APP_BUNDLE/Contents/Frameworks/agents/sandbox/memory/prompts"
cp "$AGENTS_PROMPTS_DIR"/*.md "$APP_BUNDLE/Contents/Frameworks/agents/sandbox/memory/prompts/"

mkdir -p "$STAGING_DIR"
cp -R "$APP_BUNDLE" "$STAGING_DIR/"
ln -s /Applications "$STAGING_DIR/Applications"

hdiutil create \
  -volname "$APP_NAME" \
  -srcfolder "$STAGING_DIR" \
  -ov \
  -format UDZO \
  "$DMG_PATH"

echo "Created $DMG_PATH"

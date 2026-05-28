#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_NAME="Paper Research Agent"
DIST_DIR="$PROJECT_ROOT/dist"
BUILD_DIR="$PROJECT_ROOT/build/macos"
STAGING_DIR="$BUILD_DIR/dmg-staging"
ICON_PNG="$PROJECT_ROOT/icon.png"
ICONSET_DIR="$BUILD_DIR/icon.iconset"
APP_ICON="$BUILD_DIR/app-icon.icns"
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

if [[ ! -f "$ICON_PNG" ]]; then
  echo "Missing icon asset: $ICON_PNG" >&2
  exit 1
fi

if ! command -v sips >/dev/null 2>&1; then
  echo "sips is required to build the macOS icon." >&2
  exit 1
fi

if ! command -v iconutil >/dev/null 2>&1; then
  echo "iconutil is required to build the macOS icon." >&2
  exit 1
fi

if ! command -v SetFile >/dev/null 2>&1; then
  echo "SetFile is required to mark the DMG as a custom-icon volume." >&2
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
rm -rf "$APP_BUNDLE" "$DMG_PATH" "$STAGING_DIR" "$ICONSET_DIR" "$APP_ICON"

mkdir -p "$ICONSET_DIR"
write_icon() {
  local filename="$1"
  local size="$2"
  sips -z "$size" "$size" "$ICON_PNG" --out "$ICONSET_DIR/$filename" >/dev/null
}

write_icon "icon_16x16.png" 16
write_icon "icon_16x16@2x.png" 32
write_icon "icon_32x32.png" 32
write_icon "icon_32x32@2x.png" 64
write_icon "icon_128x128.png" 128
write_icon "icon_128x128@2x.png" 256
write_icon "icon_256x256.png" 256
write_icon "icon_256x256@2x.png" 512
write_icon "icon_512x512.png" 512
write_icon "icon_512x512@2x.png" 1024

iconutil -c icns "$ICONSET_DIR" -o "$APP_ICON"

python3 -m PyInstaller \
  --noconfirm \
  --clean \
  --windowed \
  --name "$APP_NAME" \
  --icon "$APP_ICON" \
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
cp "$APP_ICON" "$STAGING_DIR/.VolumeIcon.icns"
SetFile -a C "$STAGING_DIR"

hdiutil create \
  -volname "$APP_NAME" \
  -srcfolder "$STAGING_DIR" \
  -ov \
  -format UDZO \
  "$DMG_PATH"

echo "Created $DMG_PATH"

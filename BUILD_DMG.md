# Build the macOS DMG

This file is for maintainers. It describes how to build the downloadable macOS app package from source.

## Prerequisites

- macOS
- `python3`
- `PyInstaller`

Install PyInstaller if needed:

```bash
python3 -m pip install --upgrade pyinstaller
```

## Build

From the repository root:

```bash
bash scripts/build_macos_dmg.sh
```

This produces:

- `dist/Paper Research Agent.app`
- `dist/Paper Research Agent.dmg`

## Notes

- The build script bundles the web UI assets into the app.
- The build script also copies the prompt assets required by `agents`.
- The build script uses `./icon.png` to generate the app icon and DMG volume icon.
- `icon.png` should be a square PNG.
- If you update the packaged UI or backend, rebuild the DMG before distributing it.

# Linux AppImage

Build a portable `Vector1A-<version>-x86_64.AppImage` on Linux.

## Config (XDG)

Settings and editable event YAML live outside the AppImage:

```text
~/.config/Vector1A/
  settings.json
  event_definitions.yml
  director_event_allowlist.yml
  logs/vector-console.log
```

First run copies factory YAML into that folder when missing. Gear Lever upgrades keep user edits.

## Build

Dependencies: Python 3.11+, `curl`, `libtk`/`tcl` (for the build host), optionally `xvfb-run` for headless smoke.

```bash
./packaging/build_appimage.sh
```

Outputs:

- `dist/Vector1A-<version>-x86_64.AppImage`
- `dist/Vector1A-<version>-x86_64.AppImage.sha256`

The script installs PyInstaller into `.venv` when present, stages an AppDir (`AppRun`, `.desktop`, icon), fetches `appimagetool` into `build/tools/` if needed, then runs `--smoke-test`.

## Run

```bash
chmod +x dist/Vector1A-*-x86_64.AppImage
./dist/Vector1A-*-x86_64.AppImage
```

Smoke only (no UI session):

```bash
./dist/Vector1A-*-x86_64.AppImage --smoke-test /tmp/vector-smoke.json
```

## Source run on Linux

`standalone_entry.py` also seeds `~/.config/Vector1A` so AppImage and source share one config tree.

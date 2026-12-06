# Vector 1A 1.6.0-alpha95-sg2

Senorgif fork build on upstream **`release/1.6.0-alpha95`** @ **`aa93a83`**.

Versioning uses `1.6.0-alpha{UP}-sg{K}` with a **global** `sg` serial (does not reset when UP changes). This is **sg2** on upstream floor **95** (after `1.6.0-alpha87-sg1`).

Commission with ReStim's graphical display and stimulation hardware disconnected. Vector 1A is not a medical device.

## Upstream base (included)

Everything from upstream alpha79–alpha95 remains, including Handy / VacuGlide, rest/fall/reversal and envelopes, Signal Quality, Civet multi-output curves, Pawprints, MPC/HereSphere/DeoVR direct input, and related alpha88–95 fixes.

See upstream `RELEASE_NOTES_1.6.0-alpha88.md`–`RELEASE_NOTES_1.6.0-alpha95.md` for detail.

## Fork delta (carried from sg1)

- Independent prostate stroke axis (default `L3`); no silence fallback to `L0` when MFP axis is selected
- LAN Remote API (`control_api`) beside Director (tempo stays Director-only)
- Media timeline ramp waypoints / funscript I/O and PATH sidecar auto-load helpers
- Send-capture logging
- Director event allowlist YAML policy
- Extract recipes folded to `mcb_extract_dual` / `mcb_extract_beat_dual`; beat min duration 25s
- EVT/PATH MFP dispatch helpers
- Windows **exe** packaging path retained (`build-exe.bat`) alongside upstream source ZIP
- PotPlayer clock support retained on the funscript timeline (with upstream player matrix)

## Linux (this sg2)

Linux layer ported onto alpha95 on this same version line:

- **AppImage** pack: `packaging/build_appimage.sh`, `AppRun`, `.desktop`, icon, `linux_entry.py` (PyInstaller onedir + appimagetool, headless `--smoke-test`); bundles `event_definitions.yml`, `director_event_allowlist.yml`, `vacuglide_three_minute_example.json`, `app_icon.png`
- **Config** under `~/.config/Vector1A` (`xdg_config`); editable `event_definitions.yml` and `director_event_allowlist.yml` seeded on first run; source runs share the same tree
- **Native dialogs**: xdg-desktop-portal FileChooser first, then zenity/kdialog, then Tk; also used by alpha95 Handy / VacuGlide / output panels and Direct funscript load; "Open config folder" button
- **mpv** IPC clock (`--input-ipc-server`, default `/tmp/mpvsocket`; Windows named pipe supported); Auto clock tries VLC then MPV on Linux (plus MPC/PotPlayer on Windows); MPV also feeds passage transport
- PotPlayer ctypes gated to Windows so `media_clock` imports on Linux
- Funscript/events/ramp sidecar lookup handles `\\` and `/` paths from Windows players; beside-media lookup only when the file exists on this host
- `cascade_cum` event; Linux mouse-wheel (Button-4/5) scrolling; `xdg-open` for non-executable launch targets
- `check_bluetooth_dependencies.py` works on Linux

## Downloads / upgrade

- **Windows source:** `Vector1A-1.6.0-alpha95-sg2-source-windows.zip` — extract and run `start-vector1a.bat` (Python 3.13 x64).
- **Linux AppImage:** `Vector1A-1.6.0-alpha95-sg2-x86_64.AppImage` — `chmod +x` then run; config under `~/.config/Vector1A`.
- **Windows exe (optional):** build with `build-exe.bat` / `build-exe.ps1` when a no-Python launcher is needed.

Copy `profile/Vector1A/settings.json` (Windows) or `~/.config/Vector1A/settings.json` (Linux) from a previous install to keep ports and preferences. Event companions that still call `mcb_extract` / `mcb_extract_4p` (or beat siblings) must switch to the dual names.

## Validation

Run targeted headless tests before tagging. Avoid full Tk UI spam in CI/dev loops unless intentional. No physical stimulation hardware is used for automated validation.

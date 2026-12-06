# Vector 1A 1.6.0-alpha96-sg3

Senorgif fork build on upstream **`release/1.6.0-alpha96`** @ **`4d53d40`**.

Versioning uses `1.6.0-alpha{UP}-sg{K}` with a **global** `sg` serial (does not reset when UP changes). This is **sg3** on upstream floor **96** (after `1.6.0-alpha95-sg2`).

Commission with ReStim's graphical display and stimulation hardware disconnected. Vector 1A is not a medical device.

## Upstream base (included)

Everything from upstream alpha79–alpha96 remains, including Handy / VacuGlide, rest/fall/reversal and envelopes, Signal Quality, Civet multi-output curves, Pawprints, MPC/HereSphere/DeoVR direct input, and alpha96 Prostate pulse smoothing, Prostate modes (Classic / Modes 1–4), Bottom Focus arcs for modes 1–4, and Reverse L0 (Prostate only).

See upstream `RELEASE_NOTES_1.6.0-alpha88.md`–`RELEASE_NOTES_1.6.0-alpha96.md` for detail.

## Fork delta (carried from sg2)

- Independent prostate stroke axis (default `L3`); no silence fallback to `L0` when MFP axis is selected
- Prostate motion knobs for the L3 path (Teardrop + Modes with dedicated parameters and pulse latches)
- LAN Remote API (`control_api`) beside Director (tempo stays Director-only)
- Media timeline ramp waypoints / funscript I/O and PATH sidecar auto-load helpers
- Send-capture logging
- Director event allowlist YAML policy
- Extract recipes folded to `mcb_extract_dual` / `mcb_extract_beat_dual`; beat min duration 25s
- EVT/PATH MFP dispatch helpers
- Windows **exe** packaging path retained (`build-exe.bat`) alongside upstream source ZIP
- PotPlayer clock support retained on the funscript timeline (with upstream player matrix)
- Linux AppImage pack, `xdg_config`, native dialogs / portal, mpv clock, cascade_cum

## Prostate wiring on this land

- **Follow primary L0:** upstream Prostate mode (Classic / Modes 1–4), Reverse L0, focus arcs, and Primary-style pulse smoothing / envelope / damping
- **MFP axis (L3):** fork independent stroke + individual pulse / motion controls; no silence fallback to L0

## Downloads / upgrade

- **Windows source:** `Vector1A-1.6.0-alpha96-sg3-source-windows.zip` — extract and run `start-vector1a.bat` (Python 3.13 x64).
- **Linux AppImage:** `Vector1A-1.6.0-alpha96-sg3-x86_64.AppImage` — `chmod +x` then run; config under `~/.config/Vector1A`.
- **Windows exe (optional):** build with `build-exe.bat` / `build-exe.ps1` when a no-Python launcher is needed.

Copy `profile/Vector1A/settings.json` (Windows) or `~/.config/Vector1A/settings.json` (Linux) from a previous install to keep ports and preferences. Event companions that still call `mcb_extract` / `mcb_extract_4p` (or beat siblings) must switch to the dual names.

## Validation

Run targeted headless tests before tagging. Avoid full Tk UI spam in CI/dev loops unless intentional. No physical stimulation hardware is used for automated validation.

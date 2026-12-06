"""Linux XDG config helpers (``~/.config/Vector1A``)."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys


def xdg_config_home() -> Path:
    raw = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if raw:
        return Path(raw).expanduser()
    return Path.home() / ".config"


def configure_linux_profile() -> Path:
    """Set LOCALAPPDATA so settings land in ``~/.config/Vector1A``."""
    config_home = xdg_config_home()
    os.environ["LOCALAPPDATA"] = str(config_home)
    app_dir = config_home / "Vector1A"
    app_dir.mkdir(parents=True, exist_ok=True)
    return app_dir


def factory_config_file(name: str) -> Path | None:
    """Locate packed/source YAML next to the vector1a package."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            packed = Path(meipass) / "vector1a" / name
            if packed.is_file():
                return packed
        beside = Path(sys.executable).resolve().parent / name
        if beside.is_file():
            return beside
    try:
        import vector1a
        candidate = Path(vector1a.__file__).resolve().parent / name
        if candidate.is_file():
            return candidate
    except Exception:
        pass
    return None


def seed_linux_config_yaml(app_dir: Path | None = None) -> Path:
    """Copy factory event YAML into the user config dir when missing."""
    target = app_dir or (xdg_config_home() / "Vector1A")
    target.mkdir(parents=True, exist_ok=True)
    for name in ("event_definitions.yml", "director_event_allowlist.yml"):
        dest = target / name
        if dest.is_file():
            continue
        source = factory_config_file(name)
        if source is None:
            continue
        try:
            shutil.copy2(source, dest)
        except OSError:
            pass
    return target

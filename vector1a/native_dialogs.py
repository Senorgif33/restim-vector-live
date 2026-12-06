"""Desktop-native file dialogs on Linux; Tk dialogs elsewhere.

Linux Browse/Save prefer xdg-desktop-portal FileChooser so the user's
Settings → Default apps → Open/Save dialogs backend wins (e.g. OpenXplorer).
Zenity/kdialog are fallbacks only; they bypass that preference.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tkinter import filedialog
from typing import Sequence


def _filter_patterns(filetypes: Sequence[tuple[str, str]] | None) -> list[tuple[str, str]]:
    if not filetypes:
        return [("All files", "*")]
    return [(str(label), str(patterns)) for label, patterns in filetypes]


def _zenity_filters(filetypes: Sequence[tuple[str, str]]) -> list[str]:
    args: list[str] = []
    for label, patterns in filetypes:
        parts = [p for p in patterns.replace(";", " ").split() if p]
        if not parts:
            parts = ["*"]
        args.append(f"--file-filter={label} | {' '.join(parts)}")
    return args


def _kdialog_filter(filetypes: Sequence[tuple[str, str]]) -> str:
    chunks: list[str] = []
    for label, patterns in filetypes:
        parts = [p for p in patterns.replace(";", " ").split() if p]
        if not parts:
            parts = ["*"]
        chunks.append(f"{label} ({' '.join(parts)})")
    return "\n".join(chunks)


def _run(cmd: list[str], *, env: dict[str, str] | None = None) -> str:
    try:
        completed = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=600, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if completed.returncode != 0:
        return ""
    return (completed.stdout or "").strip()


def _desktop_tokens() -> set[str]:
    raw = ":".join(
        filter(None, (
            os.environ.get("XDG_CURRENT_DESKTOP"),
            os.environ.get("DESKTOP_SESSION"),
        ))
    ).lower()
    return {part.strip() for part in raw.replace(";", ":").split(":") if part.strip()}


def _prefer_kdialog() -> bool:
    tokens = _desktop_tokens()
    return bool(tokens & {"kde", "plasma", "lxqt"})


def _system_python() -> str | None:
    for candidate in ("/usr/bin/python3", "/bin/python3", shutil.which("python3")):
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def _portal_ask(
    *,
    save: bool,
    title: str,
    initialdir: str,
) -> str | None:
    """Use xdg-desktop-portal FileChooser via system Python + Gio.

    Returns a path, ``\"\"`` on cancel, or ``None`` if portal is unavailable.
    """
    py = _system_python()
    helper = Path(__file__).resolve().with_name("portal_filechooser.py")
    if not py or not helper.is_file():
        return None
    cmd = [py, str(helper), "save" if save else "open", title]
    if initialdir:
        cmd.append(initialdir)
    try:
        completed = subprocess.run(
            cmd, check=False, capture_output=True, text=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired):
        return None
    # Helper missing Gio / portal down → treat as unavailable (fall back).
    if completed.returncode not in (0, 1):
        return None
    if "No module named" in (completed.stderr or ""):
        return None
    if completed.returncode != 0:
        return ""
    return (completed.stdout or "").strip()


def _ask_linux(
    *,
    save: bool,
    title: str,
    filetypes: Sequence[tuple[str, str]] | None,
    initialfile: str | None,
    defaultextension: str | None,
    initialdir: str | None = None,
) -> str | None:
    """Return selected path, ``\"\"`` on cancel, or ``None`` to fall back to Tk."""
    filters = _filter_patterns(filetypes)
    initialdir = str(initialdir or "")
    initialname = initialfile or ""
    if initialfile:
        folder, name = os.path.split(initialfile)
        if folder:
            initialdir = folder
            initialname = name

    portal = _portal_ask(save=save, title=title, initialdir=initialdir)
    if portal is not None:
        path = portal
        if path and save and defaultextension and not os.path.splitext(path)[1]:
            ext = defaultextension if defaultextension.startswith(".") else f".{defaultextension}"
            path = path + ext
        return path

    helpers: list[str] = []
    if _prefer_kdialog():
        helpers.extend(["kdialog", "zenity"])
    else:
        helpers.extend(["zenity", "kdialog"])

    for name in helpers:
        binary = shutil.which(name)
        if not binary:
            continue
        if name == "zenity":
            cmd = [binary, "--file-selection", f"--title={title}"]
            if save:
                cmd.append("--save")
                cmd.append("--confirm-overwrite")
            if initialdir:
                cmd.append(f"--filename={os.path.join(initialdir, initialname or '')}")
            elif initialname:
                cmd.append(f"--filename={initialname}")
            cmd.extend(_zenity_filters(filters))
            # Prefer portal-backed GTK chooser when the toolkit supports it.
            env = os.environ.copy()
            env.setdefault("GTK_USE_PORTAL", "1")
            return _run(cmd, env=env)

        cmd = [binary, "--title", title]
        if save:
            cmd.append("--getsavefilename")
        else:
            cmd.append("--getopenfilename")
        start = initialdir or os.path.expanduser("~")
        if initialname:
            start = os.path.join(start, initialname)
        cmd.append(start)
        cmd.append(_kdialog_filter(filters))
        path = _run(cmd)
        if path and save and defaultextension and not os.path.splitext(path)[1]:
            ext = defaultextension if defaultextension.startswith(".") else f".{defaultextension}"
            path = path + ext
        return path

    return None


def askopenfilename(**kwargs) -> str:
    title = str(kwargs.get("title") or "Open")
    filetypes = kwargs.get("filetypes")
    initialfile = kwargs.get("initialfile")
    if os.name != "nt":
        selected = _ask_linux(
            save=False,
            title=title,
            filetypes=filetypes,
            initialfile=initialfile,
            defaultextension=None,
            initialdir=kwargs.get("initialdir"),
        )
        if selected is not None:
            return selected
    return filedialog.askopenfilename(**kwargs) or ""


def asksaveasfilename(**kwargs) -> str:
    title = str(kwargs.get("title") or "Save")
    filetypes = kwargs.get("filetypes")
    initialfile = kwargs.get("initialfile")
    defaultextension = kwargs.get("defaultextension")
    if os.name != "nt":
        selected = _ask_linux(
            save=True,
            title=title,
            filetypes=filetypes,
            initialfile=initialfile,
            defaultextension=defaultextension,
            initialdir=kwargs.get("initialdir"),
        )
        if selected is not None:
            return selected
    return filedialog.asksaveasfilename(**kwargs) or ""


def open_folder(path: str) -> bool:
    """Open a directory in the desktop file manager. Return True on launch."""
    folder = str(path)
    try:
        if os.name == "nt":
            os.startfile(folder)  # type: ignore[attr-defined]
            return True
        opener = shutil.which("xdg-open") or shutil.which("gio")
        if opener == shutil.which("gio"):
            subprocess.Popen([opener, "open", folder])
        elif opener:
            subprocess.Popen([opener, folder])
        else:
            return False
        return True
    except OSError:
        return False

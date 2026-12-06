import os
from vector1a import native_dialogs


def test_zenity_filters_include_label_and_patterns():
    args = native_dialogs._zenity_filters([
        ("Event YAML", "*.events.yml *.events.yaml"),
        ("All files", "*.*"),
    ])
    assert args[0].startswith("--file-filter=Event YAML |")
    assert "*.events.yml" in args[0]


def test_askopenfilename_falls_back_to_tk_when_no_helper(monkeypatch):
    monkeypatch.setattr(native_dialogs, "_portal_ask", lambda **kwargs: None)
    monkeypatch.setattr(native_dialogs.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        native_dialogs.filedialog, "askopenfilename",
        lambda **kwargs: "/tmp/chosen.yml")
    path = native_dialogs.askopenfilename(title="x")
    assert path == "/tmp/chosen.yml"


def test_askopenfilename_prefers_portal(monkeypatch):
    if os.name == "nt":
        return
    monkeypatch.setattr(
        native_dialogs, "_portal_ask",
        lambda **kwargs: "/mnt/E/from-portal.yml")
    path = native_dialogs.askopenfilename(title="Select")
    assert path == "/mnt/E/from-portal.yml"


def test_askopenfilename_uses_zenity_when_portal_unavailable(monkeypatch):
    if os.name == "nt":
        return
    monkeypatch.setattr(native_dialogs, "_portal_ask", lambda **kwargs: None)
    monkeypatch.setattr(
        native_dialogs.shutil, "which",
        lambda name: "/usr/bin/zenity" if name == "zenity" else None)
    monkeypatch.setattr(
        native_dialogs, "_run",
        lambda cmd, env=None: "/mnt/E/clip.events.yml")
    path = native_dialogs.askopenfilename(
        title="Select",
        filetypes=(("YAML", "*.yml"), ("All files", "*.*")),
    )
    assert path == "/mnt/E/clip.events.yml"

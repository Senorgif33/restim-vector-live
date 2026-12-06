#!/usr/bin/env python3
"""xdg-desktop-portal FileChooser helper (system Python + Gio).

Honours the desktop's preferred FileChooser backend
(e.g. OpenXplorer via portals.conf). Prints the selected local path
to stdout. Exit 0 on success, 1 on cancel/error.
"""
from __future__ import annotations

import os
import sys
import urllib.parse


def _main() -> int:
    if len(sys.argv) < 3:
        print("usage: portal_filechooser.py open|save TITLE [START_DIR]", file=sys.stderr)
        return 1
    mode = sys.argv[1].strip().lower()
    title = sys.argv[2]
    start_dir = sys.argv[3] if len(sys.argv) > 3 else ""

    import gi
    gi.require_version("Gio", "2.0")
    gi.require_version("GLib", "2.0")
    from gi.repository import Gio, GLib

    loop = GLib.MainLoop()
    result: dict[str, object] = {"path": "", "code": 1}

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    proxy = Gio.DBusProxy.new_sync(
        bus,
        Gio.DBusProxyFlags.NONE,
        None,
        "org.freedesktop.portal.Desktop",
        "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.FileChooser",
        None,
    )

    options: dict[str, GLib.Variant] = {
        "handle_token": GLib.Variant("s", f"vector1a{os.getpid()}"),
        "modal": GLib.Variant("b", True),
    }
    if start_dir:
        folder = os.path.abspath(os.path.expanduser(start_dir))
        if os.path.isdir(folder):
            # Portal wants a null-terminated byte array for current_folder.
            options["current_folder"] = GLib.Variant("ay", folder.encode() + b"\0")

    method = "SaveFile" if mode == "save" else "OpenFile"
    args = GLib.Variant("(ssa{sv})", ("", title, options))

    def on_response(connection, sender, object_path, interface, signal, params):
        response_code = int(params[0])
        results = params[1]
        if response_code == 0 and "uris" in results:
            uris = list(results["uris"])
            if uris:
                parsed = urllib.parse.urlparse(str(uris[0]))
                if parsed.scheme == "file":
                    result["path"] = urllib.parse.unquote(parsed.path)
                    result["code"] = 0
        loop.quit()

    handle = proxy.call_sync(method, args, Gio.DBusCallFlags.NONE, -1, None)
    request_path = handle.unpack()[0]

    bus.signal_subscribe(
        None,
        "org.freedesktop.portal.Request",
        "Response",
        request_path,
        None,
        Gio.DBusSignalFlags.NONE,
        on_response,
    )

    # Also finish if the request object disappears without a signal.
    GLib.timeout_add_seconds(600, loop.quit)
    loop.run()

    if result["code"] == 0 and result["path"]:
        print(result["path"])
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(_main())

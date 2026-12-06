"""Import-only check; never starts Bluetooth discovery or connects hardware."""
from pathlib import Path
import platform
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import standalone_entry  # noqa: F401
from bleak import BleakClient, BleakScanner

if sys.platform.startswith("win"):
    if sys.version_info[:2] != (3, 13) or platform.machine().lower() not in ("amd64", "x86_64"):
        raise SystemExit("Bundled Windows Bluetooth backend requires Python 3.13 x64. No scan started.")
    from bleak.backends.winrt.client import BleakClientWinRT  # noqa: F401
    from bleak.backends.winrt.scanner import BleakScannerWinRT  # noqa: F401
    print("Civet Bluetooth dependencies load successfully (WinRT). No scan or device connection started.")
else:
    _ = (BleakClient, BleakScanner)
    print("Civet Bluetooth dependencies load successfully. No scan or device connection started.")

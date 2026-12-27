"""Build the standalone Padra Gym executable with PyInstaller.

Run this file with the Python environment that contains PySide6 and PyInstaller.
The resulting executable is written to ``dist/PadraGym.exe`` on Windows.
"""

from pathlib import Path
import os
import subprocess
import sys


DESKTOP = Path(__file__).resolve().parent
PACKAGE = DESKTOP / "padra"
ASSETS = PACKAGE / "assets"
ICON = ASSETS / "padra.ico"


def main() -> int:
    if not ICON.is_file():
        raise SystemExit(f"Application icon not found: {ICON}")

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "PadraGym",
        "--icon",
        str(ICON),
        "--add-data",
        f"{ASSETS}{os.pathsep}padra/assets",
        "--add-data",
        f"{PACKAGE / 'theme.qss'}{os.pathsep}padra",
        "main.py",
    ]
    subprocess.run(command, cwd=DESKTOP, check=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

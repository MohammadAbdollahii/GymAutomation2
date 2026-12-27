"""Build the Padra Gym Windows installer with Inno Setup.

Run this file on Windows with Inno Setup 6 or newer installed. Unless
``--skip-exe-build`` is supplied, it first builds ``dist/PadraGym.exe`` with
PyInstaller (see ``build_exe.py``) and then compiles
``installer/PadraGym.iss``. The installer is written to
``dist/installer/PadraGymSetup-<version>.exe``.
"""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


DESKTOP = Path(__file__).resolve().parent
INSTALLER_SCRIPT = DESKTOP / "installer" / "PadraGym.iss"
APP_EXE = DESKTOP / "dist" / "PadraGym.exe"
OUTPUT_DIR = DESKTOP / "dist" / "installer"
DEFAULT_VERSION = "1.0.0"
VERSION_PATTERN = re.compile(r"\d+(?:\.\d+){1,3}")


def validate_version(version):
    """Return a dotted numeric installer version or raise ``ValueError``."""
    version = str(version).strip()
    if not VERSION_PATTERN.fullmatch(version):
        raise ValueError(
            "Version must be numeric and dotted, for example 1.0.0 or 1.2.3.4; "
            f"got {version!r}"
        )
    return version


def expected_output(version):
    return OUTPUT_DIR / f"PadraGymSetup-{validate_version(version)}.exe"


def find_iscc(environ=None, which=shutil.which):
    """Find Inno Setup's command-line compiler on Windows installations."""
    environ = os.environ if environ is None else environ
    candidates = []

    for command in ("ISCC.exe", "ISCC", "iscc.exe", "iscc"):
        found = which(command)
        if found:
            candidates.append(Path(found))

    bases = [
        environ.get("ProgramFiles"),
        environ.get("ProgramFiles(x86)"),
        environ.get("LOCALAPPDATA"),
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("LOCALAPPDATA"),
    ]
    for base in bases:
        if not base:
            continue
        base_path = Path(base)
        candidates.extend(
            [
                base_path / "Inno Setup 7" / "ISCC.exe",
                base_path / "Inno Setup 6" / "ISCC.exe",
            ]
        )
        # The per-user Inno Setup layout used by some installers.
        candidates.append(base_path / "Programs" / "Inno Setup 6" / "ISCC.exe")

    chocolatey_bin = environ.get("ChocolateyInstall") or os.environ.get("ChocolateyInstall")
    if chocolatey_bin:
        candidates.append(Path(chocolatey_bin) / "bin" / "iscc.exe")
    candidates.append(Path(r"C:\ProgramData\Chocolatey\bin\iscc.exe"))

    seen = set()
    for candidate in candidates:
        key = str(candidate).lower()
        if key in seen:
            continue
        seen.add(key)
        if candidate.is_file():
            return candidate
    return None


def build_command(iscc, version):
    return [
        str(iscc),
        f"/DMyAppVersion={validate_version(version)}",
        str(INSTALLER_SCRIPT),
    ]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Build the Padra Gym Windows installer")
    parser.add_argument(
        "--version",
        default=DEFAULT_VERSION,
        help=f"Installer version (default: {DEFAULT_VERSION})",
    )
    parser.add_argument(
        "--skip-exe-build",
        action="store_true",
        help="Reuse the existing dist/PadraGym.exe instead of rebuilding it",
    )
    parser.add_argument(
        "--iscc",
        type=Path,
        default=None,
        help="Explicit path to Inno Setup's ISCC.exe compiler",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the Inno Setup command without building anything",
    )
    args = parser.parse_args(argv)
    try:
        args.version = validate_version(args.version)
    except ValueError as exc:
        parser.error(str(exc))
    return args


def main(argv=None) -> int:
    args = parse_args(argv)

    if not INSTALLER_SCRIPT.is_file():
        raise SystemExit(f"Installer script not found: {INSTALLER_SCRIPT}")

    if args.iscc is not None and not args.iscc.is_file():
        raise SystemExit(f"Inno Setup compiler not found: {args.iscc}")

    if sys.platform != "win32" and not args.dry_run:
        raise SystemExit(
            "The Windows installer must be built on Windows. "
            "Use --dry-run on another platform to inspect the compiler command."
        )

    if args.dry_run:
        iscc = args.iscc or find_iscc() or Path("ISCC.exe")
        print(subprocess.list2cmdline(build_command(iscc, args.version)))
        return 0

    if not args.skip_exe_build:
        import build_exe

        build_exe.main()

    if not APP_EXE.is_file() or APP_EXE.stat().st_size == 0:
        raise SystemExit(
            f"Application executable not found or empty: {APP_EXE}. "
            "Run build_exe.py first or omit --skip-exe-build."
        )

    iscc = args.iscc or find_iscc()
    if iscc is None:
        raise SystemExit(
            "Inno Setup compiler (ISCC.exe) was not found. Install Inno Setup 6 or newer "
            "from https://jrsoftware.org/isdl.php or run: choco install innosetup -y"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = expected_output(args.version)
    output.unlink(missing_ok=True)

    subprocess.run(build_command(iscc, args.version), cwd=DESKTOP, check=True)

    if not output.is_file() or output.stat().st_size == 0:
        raise SystemExit(f"Inno Setup did not create the expected installer: {output}")
    if output.read_bytes()[:2] != b"MZ":
        raise SystemExit(f"Created installer is not a Windows executable: {output}")

    print(f"Built installer: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

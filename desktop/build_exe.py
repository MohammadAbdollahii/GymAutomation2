"""Build the standalone Padra Gym executable with PyInstaller.

Run this file with the Python environment that contains PySide6 and PyInstaller.
The resulting executable is written to ``dist/PadraGym.exe`` on Windows.
"""

import ctypes
import os
from collections import namedtuple
from pathlib import Path
import struct
import subprocess
import sys


DESKTOP = Path(__file__).resolve().parent
PACKAGE = DESKTOP / "padra"
ASSETS = PACKAGE / "assets"
ICON = ASSETS / "padra.ico"
OUTPUT = DESKTOP / "dist" / "PadraGym.exe"
EXPECTED_ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)

RT_ICON = 3
RT_GROUP_ICON = 14
LOAD_LIBRARY_AS_DATAFILE = 0x00000002
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

IconEntry = namedtuple(
    "IconEntry",
    "width_byte height_byte size payload",
)


def read_ico(path):
    """Read and syntactically validate a multi-size Windows ICO file."""
    data = Path(path).read_bytes()
    if len(data) < 6:
        raise SystemExit(f"Application icon is too small to be an ICO file: {path}")

    reserved, icon_type, count = struct.unpack_from("<HHH", data, 0)
    if reserved != 0 or icon_type != 1 or count == 0:
        raise SystemExit(f"Application icon is not a valid ICO file: {path}")

    entries = []
    for index in range(count):
        entry_offset = 6 + index * 16
        if entry_offset + 16 > len(data):
            raise SystemExit(f"Application icon directory is truncated: {path}")
        width_byte, height_byte, colors, reserved_byte, planes, bits, size, offset = (
            struct.unpack_from("<BBBBHHII", data, entry_offset)
        )
        width = width_byte or 256
        height = height_byte or 256
        if width != height or colors != 0 or reserved_byte != 0 or planes != 1 or bits != 32:
            raise SystemExit(f"Unsupported icon directory entry in {path}: {index + 1}")
        if offset < 0 or size <= 0 or offset + size > len(data):
            raise SystemExit(f"Icon image {index + 1} is outside {path}")
        entries.append(
            IconEntry(width_byte, height_byte, width, data[offset : offset + size])
        )
    return entries


def validate_icon(path):
    """Require classic DIB frames below 256px and a PNG frame at 256px.

    PyInstaller copies ICO payloads verbatim into RT_ICON resources. Keeping
    the small frames as uncompressed DIBs is the form understood by the widest
    range of Windows shell/resource loaders; the 256px frame is PNG-compressed
    as recommended for Vista and later.
    """
    entries = read_ico(path)
    sizes = tuple(entry.size for entry in entries)
    if sizes != EXPECTED_ICON_SIZES:
        raise SystemExit(
            f"Application icon must contain sizes {EXPECTED_ICON_SIZES}; found {sizes}: {path}"
        )

    for entry in entries:
        payload = entry.payload
        if entry.size < 256:
            if len(payload) < 40:
                raise SystemExit(f"Icon frame {entry.size}px is truncated: {path}")
            header = struct.unpack_from("<IiiHHI", payload, 0)
            expected = (40, entry.size, entry.size * 2, 1, 32, 0)
            if header != expected:
                raise SystemExit(
                    f"Icon frame {entry.size}px must be a 32-bit DIB; found header {header}: {path}"
                )
        else:
            if len(payload) < 24 or not payload.startswith(PNG_SIGNATURE):
                raise SystemExit(f"Icon frame 256px must be PNG-compressed: {path}")
            png_width, png_height = struct.unpack_from(">II", payload, 16)
            if (png_width, png_height) != (256, 256):
                raise SystemExit(f"Icon PNG frame has size {png_width}x{png_height}: {path}")
    return entries


def _load_resource(kernel32, module, resource_type, resource_id):
    info = kernel32.FindResourceW(
        module, ctypes.c_void_p(resource_id), ctypes.c_void_p(resource_type)
    )
    if not info:
        raise OSError(ctypes.get_last_error(), "FindResourceW failed")

    handle = kernel32.LoadResource(module, info)
    if not handle:
        raise OSError(ctypes.get_last_error(), "LoadResource failed")

    pointer = kernel32.LockResource(handle)
    if not pointer:
        raise OSError(ctypes.get_last_error(), "LockResource failed")
    return ctypes.string_at(pointer, kernel32.SizeofResource(module, info))


def verify_embedded_icon(exe_path, ico_path):
    """Verify that the finished Windows EXE contains the intended icon resources."""
    if sys.platform != "win32":
        return False

    entries = validate_icon(ico_path)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LoadLibraryExW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint]
    kernel32.LoadLibraryExW.restype = ctypes.c_void_p
    kernel32.FindResourceW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    kernel32.FindResourceW.restype = ctypes.c_void_p
    kernel32.LoadResource.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.LoadResource.restype = ctypes.c_void_p
    kernel32.LockResource.argtypes = [ctypes.c_void_p]
    kernel32.LockResource.restype = ctypes.c_void_p
    kernel32.SizeofResource.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    kernel32.SizeofResource.restype = ctypes.c_uint
    kernel32.FreeLibrary.argtypes = [ctypes.c_void_p]
    kernel32.FreeLibrary.restype = ctypes.c_bool

    module = kernel32.LoadLibraryExW(str(exe_path), None, LOAD_LIBRARY_AS_DATAFILE)
    if not module:
        raise SystemExit(f"Unable to open the built executable for icon verification: {exe_path}")

    try:
        group = _load_resource(kernel32, module, RT_GROUP_ICON, 1)
        if len(group) < 6:
            raise SystemExit("Built executable has a truncated RT_GROUP_ICON resource")
        _reserved, _type, count = struct.unpack_from("<HHH", group, 0)
        if count != len(entries) or len(group) != 6 + count * 14:
            raise SystemExit("Built executable has an unexpected RT_GROUP_ICON resource")

        for index, entry in enumerate(entries):
            group_entry = struct.unpack_from("<BBBBHHIH", group, 6 + index * 14)
            expected_group_entry = (
                entry.width_byte,
                entry.height_byte,
                0,
                0,
                1,
                32,
                len(entry.payload),
                index + 1,
            )
            if group_entry != expected_group_entry:
                raise SystemExit(
                    f"Built executable icon entry {index + 1} does not match {ico_path}"
                )
            payload = _load_resource(kernel32, module, RT_ICON, index + 1)
            if payload != entry.payload:
                raise SystemExit(
                    f"Built executable icon frame {entry.size}px does not match {ico_path}"
                )
    except OSError as exc:
        raise SystemExit(f"Unable to verify the icon embedded in {exe_path}: {exc}") from exc
    finally:
        kernel32.FreeLibrary(module)
    return True


def refresh_windows_icon_cache():
    """Ask Windows to rebuild its icon cache after replacing an executable icon."""
    if sys.platform != "win32":
        return
    refresher = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "ie4uinit.exe"
    if not refresher.is_file():
        return
    try:
        subprocess.run(
            [str(refresher), "-show"],
            check=False,
            timeout=15,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def main() -> int:
    if not ICON.is_file():
        raise SystemExit(f"Application icon not found: {ICON}")
    validate_icon(ICON)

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

    if sys.platform == "win32":
        if not OUTPUT.is_file():
            raise SystemExit(f"PyInstaller did not create the expected executable: {OUTPUT}")
        verify_embedded_icon(OUTPUT, ICON)
        refresh_windows_icon_cache()
        print(f"Verified embedded application icon: {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Bundle the runnable Qt example, its preview and the embeddable widget."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parents[1]
desktop = root / "desktop"
package = desktop / "padra"
files = [
    desktop / "README.md",
    desktop / "requirements.txt",
    desktop / "preview.png",
    *desktop.glob("*.py"),
    *package.glob("*.py"),
    desktop / "installer" / "PadraGym.iss",
    package / "theme.qss",
    *(package / "assets").glob("*"),
]
with ZipFile(root / "Padra-PySide6.zip", "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
    for file in sorted(files):
        if file.is_file() and not file.name.startswith("."):
            archive.write(file, "Padra-PySide6/" + file.relative_to(desktop).as_posix())

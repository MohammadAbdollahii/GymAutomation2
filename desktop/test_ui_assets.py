import ast
import json
import struct
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class UiAssetTests(unittest.TestCase):
    def test_executable_icon_is_available(self):
        icon = ROOT / "padra" / "assets" / "padra.ico"
        data = icon.read_bytes()
        self.assertEqual(struct.unpack_from("<HHH", data, 0), (0, 1, 7))

        sizes = []
        for index in range(7):
            width_byte, height_byte, colors, reserved, planes, bits, size, offset = (
                struct.unpack_from("<BBBBHHII", data, 6 + index * 16)
            )
            width = width_byte or 256
            height = height_byte or 256
            sizes.append(width)
            self.assertEqual(width, height)
            self.assertEqual((colors, reserved, planes, bits), (0, 0, 1, 32))

            payload = data[offset : offset + size]
            self.assertEqual(len(payload), size)
            with self.subTest(size=width):
                if width < 256:
                    # Small frames must be classic 32-bit DIB icon images, not PNGs,
                    # for maximum compatibility with Windows Explorer/resource loaders.
                    self.assertEqual(
                        struct.unpack_from("<IiiHHI", payload, 0),
                        (40, width, width * 2, 1, 32, 0),
                    )
                else:
                    self.assertTrue(payload.startswith(b"\x89PNG\r\n\x1a\n"))
                    self.assertEqual(struct.unpack_from(">II", payload, 16), (256, 256))
        self.assertEqual(sizes, [16, 24, 32, 48, 64, 128, 256])

    def test_static_widget_icons_are_available(self):
        icons = json.loads((ROOT / "padra" / "assets" / "icons.json").read_text(encoding="utf-8"))
        missing = []
        for path in ROOT.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                    continue
                if node.func.id not in {"Button", "Icon", "action"}:
                    continue
                names = [
                    keyword.value.value
                    for keyword in node.keywords
                    if keyword.arg == "glyph"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                ]
                if node.func.id in {"Button", "Icon"} and len(node.args) >= 2:
                    glyph = node.args[1]
                    if isinstance(glyph, ast.Constant) and isinstance(glyph.value, str):
                        names.append(glyph.value)
                missing.extend((path.name, node.lineno, name) for name in names if name not in icons)
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()

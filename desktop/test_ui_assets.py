import ast
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class UiAssetTests(unittest.TestCase):
    def test_executable_icon_is_available(self):
        icon = ROOT / "padra" / "assets" / "padra.ico"
        data = icon.read_bytes()
        self.assertEqual(data[:4], b"\x00\x00\x01\x00")
        self.assertGreater(int.from_bytes(data[4:6], "little"), 0)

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

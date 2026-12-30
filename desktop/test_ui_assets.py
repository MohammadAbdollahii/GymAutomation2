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

    def test_desktop_backup_restore_has_no_four_mb_limit(self):
        demo_data = (ROOT / "demo_data.py").read_text(encoding="utf-8")
        tree = ast.parse(demo_data)
        read_club = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "read_club"
        )
        constants = [
            node.value
            for node in ast.walk(read_club)
            if isinstance(node, ast.Constant) and isinstance(node.value, int)
        ]
        self.assertNotIn(4_000_000, constants)
        self.assertNotIn(
            "MAX_DESKTOP_JSON_BYTES",
            (ROOT / "desktop_migration.py").read_text(encoding="utf-8"),
        )
        self.assertNotIn(
            "بیشتر از ۴ مگابایت",
            (ROOT / "demo_pages.py").read_text(encoding="utf-8"),
        )

    def test_app_starts_on_reception_page(self):
        tree = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
        initial = None
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign) or len(node.targets) != 1:
                continue
            target = node.targets[0]
            if not isinstance(target, ast.Tuple) or not isinstance(node.value, ast.Tuple):
                continue
            attrs = [
                element.attr if isinstance(element, ast.Attribute) else None
                for element in target.elts
            ]
            if attrs == ["department", "page", "tab"]:
                initial = {
                    attr: element.value if isinstance(element, ast.Constant) else None
                    for attr, element in zip(attrs, node.value.elts)
                }
                break
        self.assertIsNotNone(initial)
        self.assertEqual(initial["page"], "reception")

    def test_production_app_has_no_sample_data_or_default_password(self):
        demo_data = (ROOT / "demo_data.py").read_text(encoding="utf-8")
        self.assertNotIn("DEMO_PASSWORD", demo_data)
        self.assertNotIn("def sample(", demo_data)
        self.assertNotIn("امیر رضایی", demo_data)
        self.assertNotIn("۱۲۳۴۵۶۷۸", demo_data)

        club_db = (ROOT / "club_db.py").read_text(encoding="utf-8")
        self.assertIn("def empty_club(", club_db)
        self.assertIn("def auto_backup_due(", club_db)
        self.assertIn("def migrate_legacy_data_folder(", club_db)

        main_text = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('app.setApplicationName("PadraGym")', main_text)
        self.assertIn("empty_club()", main_text)
        self.assertNotIn("PadraDesignPreview", main_text)
        self.assertNotIn("sample()", main_text)

        dialogs = (ROOT / "demo_dialogs.py").read_text(encoding="utf-8")
        self.assertNotIn("رمز اولیه در پیش‌نمایش", dialogs)
        self.assertNotIn("نمونه طراحی است", dialogs)

    def test_member_form_reception_and_calendar_delivery_requirements(self):
        pages = (ROOT / "demo_pages.py").read_text(encoding="utf-8")
        dialogs = (ROOT / "demo_dialogs.py").read_text(encoding="utf-8")
        calendar = (ROOT / "jalali_date.py").read_text(encoding="utf-8")
        stylesheet = (ROOT / "padra" / "theme.qss").read_text(encoding="utf-8")

        # Phone is optional in the member form (Editor skips empty check).
        self.assertIn("optional_fields", dialogs)
        self.assertIn("شماره همراه (اختیاری)", pages)
        self.assertIn("optional=True", pages)

        # Remaining days/sessions stay editable in the edit form, but in the
        # registration form they are plan information text, not fields.
        self.assertIn('editor.line("days", "روز باقی‌مانده"', pages)
        self.assertIn('"sessionsLeft",\n                "جلسه باقی‌مانده",', pages)
        self.assertNotIn('editor.fields["days"]', pages)
        self.assertNotIn('editor.fields["sessionsLeft"]', pages)
        self.assertIn("روز اعتبار پلن:", pages)

        # Reception lists present members first, separated by a subtle line,
        # with green entry and red exit actions.
        self.assertIn("present_member_rows", pages)
        self.assertIn("absent_member_rows", pages)
        self.assertIn("class RowSeparator", pages)
        self.assertIn('ENTRY_COLOR = "#4ADE80"', pages)
        self.assertIn('EXIT_COLOR = "#F87171"', pages)
        self.assertIn("ENTRY_COLOR)", pages)
        self.assertIn("EXIT_COLOR)", pages)

        # Calendar day numbers have an explicit gold color in the stylesheet
        # instead of inheriting the (possibly black) system palette.
        self.assertIn('setObjectName("calendarDay")', calendar)
        self.assertIn("QPushButton#calendarDay", stylesheet)
        self.assertIn("color: #F3C94F;", stylesheet)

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

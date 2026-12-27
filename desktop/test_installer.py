import re
import tempfile
import unittest
from pathlib import Path

import build_installer


ROOT = Path(__file__).resolve().parent
SCRIPT = ROOT / "installer" / "PadraGym.iss"


class InstallerScriptTests(unittest.TestCase):
    def test_installer_script_is_complete(self):
        script = SCRIPT.read_text(encoding="utf-8")

        self.assertRegex(
            script,
            r"AppId=\{\{[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\}",
        )
        self.assertIn('AppName={#MyAppName}', script)
        self.assertIn(r'Source: "..\dist\{#MyAppExeName}"', script)
        self.assertIn(r'SetupIconFile=..\padra\assets\padra.ico', script)
        self.assertIn(r'OutputBaseFilename=PadraGymSetup-{#MyAppVersion}', script)
        self.assertIn(r'Name: "{group}\{#MyAppName}"', script)
        self.assertIn(r'Name: "{autodesktop}\{#MyAppName}"', script)
        self.assertIn(r'Filename: "{app}\{#MyAppExeName}"', script)
        self.assertNotIn("YOUR-", script)

    def test_version_validation(self):
        self.assertEqual(build_installer.validate_version(" 1.2.3 "), "1.2.3")
        self.assertEqual(build_installer.validate_version("2.0"), "2.0")
        self.assertEqual(build_installer.validate_version("1.2.3.4"), "1.2.3.4")

        for invalid in ("", "v1.0.0", "1.0.0-beta", "1..0", "1.2.3.4.5", "latest"):
            with self.subTest(version=invalid):
                with self.assertRaises(ValueError):
                    build_installer.validate_version(invalid)

    def test_expected_output_and_command(self):
        self.assertEqual(
            build_installer.expected_output("1.2.3").name,
            "PadraGymSetup-1.2.3.exe",
        )

        compiler = Path("C:/Inno/ISCC.exe")
        command = build_installer.build_command(compiler, "1.2.3")
        self.assertEqual(command[0], str(compiler))
        self.assertEqual(command[1], "/DMyAppVersion=1.2.3")
        self.assertTrue(command[2].endswith("PadraGym.iss"))

    def test_find_iscc_searches_program_files_x86(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            compiler = base / "Inno Setup 6" / "ISCC.exe"
            compiler.parent.mkdir(parents=True)
            compiler.touch()
            environ = {"ProgramFiles(x86)": str(base)}

            found = build_installer.find_iscc(environ=environ, which=lambda _command: None)

        self.assertEqual(found, compiler)

    def test_guid_is_well_formed(self):
        script = SCRIPT.read_text(encoding="utf-8")
        match = re.search(r"AppId=\{\{([0-9A-F-]+)\}", script)
        self.assertIsNotNone(match)
        self.assertEqual(len(match.group(1)), 36)


if __name__ == "__main__":
    unittest.main()

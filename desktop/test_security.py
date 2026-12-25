"""Small regression suite for the Qt form and its demo adapter."""

import os
import tempfile
import time
import unittest
from pathlib import Path

from demo_data import DEMO_PASSWORD, DemoAccess
from padra import SecurityPanel
from padra.security import checks, strong_password
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit


class PasswordTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.panel = SecurityPanel()
        self.fields = [field.edit for field in self.panel.inputs]
        self.addCleanup(self.panel.deleteLater)

    def fill(self, *values):
        for field, value in zip(self.fields, values):
            field.setText(value)

    def test_selection_clears_and_masks_private_fields(self):
        self.assertEqual(self.panel.layoutDirection(), Qt.LayoutDirection.RightToLeft)
        self.fill(DEMO_PASSWORD)
        self.panel.suggest.click()
        self.assertEqual(self.fields[1].text(), self.fields[2].text())
        self.assertTrue(all(checks(self.fields[1].text())))
        self.assertEqual(self.fields[1].echoMode(), QLineEdit.EchoMode.Normal)
        self.panel.buttons["women"].click()
        self.assertEqual(self.panel.section, "women")
        for item in self.fields:
            self.assertFalse(item.text())
            self.assertEqual(item.echoMode(), QLineEdit.EchoMode.Password)

    def test_invalid_values_never_reach_the_host(self):
        requests = []
        self.panel.changeRequested.connect(lambda *args: requests.append(args))
        valid = strong_password()
        for values, invalid_field in [
            (("", valid, valid), 0),
            ((DEMO_PASSWORD, "weak", "weak"), 1),
            ((valid, valid, valid), 1),
            ((DEMO_PASSWORD, valid, "different"), 2),
        ]:
            self.fill(*values)
            self.panel.submit()
            self.assertTrue(self.panel.inputs[invalid_field].invalid)
        self.assertFalse(requests)

    def test_change_uses_only_the_selected_section(self):
        requests = []
        saved = []
        self.panel.changeRequested.connect(lambda *args: requests.append(args))
        self.panel.passwordChanged.connect(saved.append)
        self.panel.select_section("accounts")
        value = strong_password()
        self.fill(DEMO_PASSWORD, value, value)
        self.panel.submit()
        self.panel.submit()
        self.assertEqual(requests, [("accounts", DEMO_PASSWORD, value)])
        self.panel.finish_change(False, "خطای بررسی رمز")
        self.assertFalse(saved)
        self.assertTrue(self.panel.inputs[0].invalid)
        self.panel.submit()
        self.panel.finish_change(True)
        self.assertEqual(saved, ["accounts"])
        self.assertFalse(any(field.text() for field in self.fields))

    def test_local_demo_round_trip(self):
        with tempfile.TemporaryDirectory() as temp:
            service = DemoAccess(Path(temp))
            service.finished.connect(self.panel.finish_change)
            self.panel.changeRequested.connect(service.change)

            def attempt(section, current, new):
                self.panel.select_section(section)
                self.fill(current, new, new)
                self.panel.submit()
                deadline = time.monotonic() + 5
                while self.panel.busy and time.monotonic() < deadline:
                    QTest.qWait(10)
                self.assertFalse(self.panel.busy)
                return not self.fields[0].text()

            first, second = strong_password(), strong_password()
            self.assertTrue(attempt("men", DEMO_PASSWORD, first))
            stored = (Path(temp) / "demo-access.ini").read_text(encoding="utf-8")
            self.assertNotIn(first, stored)
            self.assertFalse(attempt("men", DEMO_PASSWORD, second))
            self.assertTrue(attempt("men", first, second))
            self.assertTrue(attempt("women", DEMO_PASSWORD, first))


if __name__ == "__main__":
    unittest.main()

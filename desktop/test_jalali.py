import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from jalali import (
    JalaliDateError,
    format_jalali,
    jalali_first_weekday,
    jalali_to_gregorian,
    parse_jalali_date,
    shift_month,
    start_of_jalali_month,
    to_jalali,
)


class JalaliTests(unittest.TestCase):
    def test_known_nowruz_dates(self):
        self.assertEqual(to_jalali(date(2024, 3, 20)), (1403, 1, 1))
        self.assertEqual(to_jalali(date(2025, 3, 21)), (1404, 1, 1))
        self.assertEqual(to_jalali(date(2026, 3, 21)), (1405, 1, 1))
        self.assertEqual(jalali_to_gregorian(1404, 1, 1), date(2025, 3, 21))
        self.assertEqual(start_of_jalali_month(date(2026, 11, 23)), date(2026, 11, 22))

    def test_round_trip_across_leap_years(self):
        start = date(2020, 1, 1)
        for offset in range(0, 4018, 7):
            gregorian = start + timedelta(days=offset)
            jalali = to_jalali(gregorian)
            self.assertEqual(jalali_to_gregorian(*jalali), gregorian)

    def test_parse_persian_digits_and_separators(self):
        expected = date(2026, 11, 22)
        self.assertEqual(parse_jalali_date("۱۴۰۵/۰۹/۰۱"), expected)
        self.assertEqual(parse_jalali_date("1405-09-01"), expected)
        self.assertEqual(parse_jalali_date("1405.09.01"), expected)
        self.assertEqual(format_jalali(expected, True), "۱۴۰۵/۰۹/۰۱")

    def test_invalid_dates_are_rejected(self):
        for value in ("1405/13/01", "1405/02/32", "1405/09", "not-a-date"):
            with self.subTest(value=value), self.assertRaises(JalaliDateError):
                parse_jalali_date(value)

    def test_month_navigation_and_weekday_column(self):
        self.assertEqual(shift_month(1405, 1, -1), (1404, 12))
        self.assertEqual(shift_month(1404, 12, 1), (1405, 1))
        # 1404/01/01 was a Friday; Saturday is column zero.
        self.assertEqual(jalali_first_weekday(1404, 1), 6)


if __name__ == "__main__":
    unittest.main()

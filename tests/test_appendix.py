import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features import appendix, parsing


class TestTestRanges(unittest.TestCase):
    def test_ranges_split_at_detected_test_annotation_blocks(self):
        text = (
            "/// @case A\n"
            "#[test]\n"
            "fn a() {}\n"
            "\n"
            "fn helper() {}\n"     # unannotated code stays with test a
            "/// @feature B\n"     # detected, non-backing test b starts
            "#[test]\n"
            "fn b() {}\n"
            "/// @case C\n"        # last test c starts
            "#[test]\n"
            "fn c() {}\n"
        )
        parsed = parsing.parse_text(text)
        ranges = appendix.test_ranges(text.splitlines(), parsed)
        self.assertEqual(
            [(t.name, start, end) for t, start, end in ranges],
            [("a", 1, 5), ("b", 6, 8), ("c", 9, 11)],
        )


if __name__ == "__main__":
    unittest.main()

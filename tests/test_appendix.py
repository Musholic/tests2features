# @topic Output & Templates
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features import appendix
from tests2features.parsing import rust


class TestTestRanges(unittest.TestCase):
    # @topic Embedding test sources
    # @case Test ranges split at detected test annotation blocks
    def test_ranges_split_at_detected_test_annotation_blocks(self):
        text = (
            "/// @case A\n"
            "#[test]\n"
            "fn a() {}\n"
            "\n"
            "fn helper() {}\n"     # unannotated code stays with test a
            "/// @topic B\n"     # detected, non-backing test b starts
            "#[test]\n"
            "fn b() {}\n"
            "/// @case C\n"        # last test c starts
            "#[test]\n"
            "fn c() {}\n"
        )
        parsed = rust.parse(text)
        ranges = appendix.test_ranges(text.splitlines(), parsed)
        self.assertEqual(
            [(t.block_line, start, end) for t, start, end in ranges],
            [(1, 1, 5), (6, 6, 8), (9, 9, 11)],
        )


class TestTrimListing(unittest.TestCase):
    # @topic Trimming embedded listings
    # @case Listings dedent and trim blank edges
    def test_trim_listing_dedents_and_trims_blank_edges(self):
        lines = [
            "    /// @case A",
            "    #[test]",
            "    fn a() {}",
            "    fn helper() {}",
            "",
        ]
        self.assertEqual(
            appendix.trim_listing(lines),
            "/// @case A\n#[test]\nfn a() {}\nfn helper() {}",
        )

    # @case Zero-indent listings are left unchanged
    def test_trim_listing_leaves_zero_indent_unchanged(self):
        lines = ["/// @case A", "#[test]", "fn a() {}"]
        self.assertEqual(
            appendix.trim_listing(lines),
            "/// @case A\n#[test]\nfn a() {}",
        )


if __name__ == "__main__":
    unittest.main()

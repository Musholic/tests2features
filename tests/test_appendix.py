# @topic Output & Templates
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features import appendix
from tests2features.parsing import rust
from test_integration import EMBED_APPENDIX_GOLDEN, FUSE_FIXTURE

ROOT = Path(__file__).resolve().parents[1]


def _run(tmp, files, extra=()):
    fixture_dir = Path(tmp) / "tests"
    fixture_dir.mkdir(exist_ok=True)
    for name, content in files.items():
        (fixture_dir / name).write_text(content, encoding="utf-8")
    return subprocess.run(
        [str(ROOT / "tests2features"), "tests", *extra,
         "--output-dir", "fragments"],
        cwd=tmp,
        capture_output=True,
        text=True,
    )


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


class TestEmbeddedSources(unittest.TestCase):
    # @topic Embedded sources
    # @case `--embed-source` links backings inline as numbered anchor links
    def test_embed_source_links_are_inline_check_mark_anchor_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--embed-source", "--base-url", "https://example.com/repo"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            part = (
                Path(tmp) / "fragments" / "generated" / "fuse-filesystem" / "tests"
                / "fuse_integration.adoc"
            ).read_text(encoding="utf-8")
            self.assertIn(
                "* Read files through the FUSE mount."
                "link:#src-tests-fuse_integration.rs-4[✓]",
                part,
            )
            self.assertNotIn("footnote:[", part)
            self.assertNotIn("link:https://example.com/repo", part)
            self.assertNotIn("[`test_read`]", part)
            self.assertNotIn("]", part.replace("[✓]", ""))

    # @case `--embed-source` writes a test sources appendix and appends its include last
    def test_embed_source_appendix_fragment_and_template_include(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--embed-source", "--base-url", "https://example.com/repo"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (Path(tmp) / "fragments" / "generated" / "test-sources.adoc").read_bytes(),
                EMBED_APPENDIX_GOLDEN.encode("utf-8"),
            )
            self.assertEqual(
                (Path(tmp) / "fragments" / "template.adoc").read_bytes(),
                ("= Feature catalog\n:toc:\n:source-highlighter: highlight.js\n\n"
                 "// The generator updates this file in place, adding missing\n"
                 "// includes; your reordering is preserved.\n\n"
                 "include::generated/fuse-filesystem/header.adoc[]\n\n"
                 "include::generated/fuse-filesystem/tests/fuse_integration.adoc[]\n\n"
                 "include::generated/test-sources.adoc[]\n").encode("utf-8"),
            )

    # @case Duplicate test names in one file keep distinct ranges and anchors for both backings
    def test_embed_source_duplicate_names_keep_distinct_ranges(self):
        fixture = (
            "//! @topic Duplicate backings\n"
            "/// @topic A feature backed by the same test name twice\n"
            "/// @desc A desc.\n"
            "/// @case First\n#[test]\nfn test_same_name() { /* first */ }\n\n"
            "/// @case Second\n#[test]\nfn test_same_name() { /* second */ }\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(
                tmp, {"duplicate_name.rs": fixture}, extra=["--embed-source"]
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            appendix = (
                Path(tmp) / "fragments" / "generated" / "test-sources.adoc"
            ).read_text(encoding="utf-8")
            self.assertIn(
                "[[src-tests-duplicate_name.rs-2]]", appendix
            )
            self.assertIn(
                "[[src-tests-duplicate_name.rs-8]]", appendix
            )
            self.assertIn("/* first */", appendix)
            self.assertIn("/* second */", appendix)


if __name__ == "__main__":
    unittest.main()

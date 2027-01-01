# @topic Validation
# @desc Validation runs on every generation, before anything is
#   written. Incomplete or contradictory annotations fail loudly with file
#   and line, so a bad annotation can never silently produce a misleading
#   catalog.
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing.rust import parse as _parse_rust
from tests2features.validation import validate_files
from test_integration import FUSE_FIXTURE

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


def _validate(pairs):
    return validate_files([(path, _parse_rust(text)) for path, text in pairs])


class TestValidation(unittest.TestCase):
    # @topic Every run validates before writing
    # @desc The vocabulary is exactly `@topic`, `@desc`, and `@case`; any
    #   other tag fails. A `@case` with no `@topic` in scope dangles at
    #   the test's line, and conflicting `@desc` values are reported at
    #   the later occurrence.
    # @case A `@case` with no `@topic` in scope fails at the block's line
    def test_dangling_case_without_topic(self):
        errors = _validate([
            ("a.rs",
             "/// @case A\n#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 1, "dangling @case without a resolved topic")],
        )

    # @case A `@desc` before any `@topic` is the file's intro text, not an error
    def test_dangling_desc_without_topic_is_intro_not_error(self):
        # A @desc before any @topic is the file's intro text, not an error.
        errors = _validate([
            ("a.rs",
             "//! @desc Intro\n"
             "/// @topic T\n/// @case A\n#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(errors, [])

    # @case A file intro in a file that never opens a @topic fails at the intro's line
    def test_intro_without_topic_fails(self):
        errors = _validate([
            ("a.rs", "//! @desc Intro\nfn helper() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 1, "@desc before any @topic in a file with no @topic")],
        )

    # @case A repeated `@desc` on the same topic fails at the later block even when the text is identical
    def test_repeated_desc_conflicts_even_when_identical(self):
        errors = _validate([
            ("a.rs",
             "/// @topic T\n/// @desc First\n/// @case A\n#[test]\nfn first() {}\n"
             "/// @topic T\n/// @desc First\n/// @case B\n#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 6, 'conflicting @desc for topic "T"')],
        )

    # @case A file intro conflicting with a depth-0 `@desc` on the same top-level topic fails at the intro's line
    def test_intro_conflicting_with_topic_desc_fails(self):
        errors = _validate([
            ("a.rs",
             "//! @desc Intro\n"
             "/// @topic T\n/// @desc Topic desc\n/// @case A\n#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 1, 'conflicting file intro and @desc for topic "T"')],
        )

    # @case A second `@desc` before any `@topic` in the same file fails even when the text is identical
    def test_repeated_identical_intro_fails(self):
        errors = _validate([
            ("a.rs",
             "//! @desc Intro\n\n/// @desc Intro\n\n"
             "/// @topic T\n/// @case A\n#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(errors, [("a.rs", 3, "conflicting file intro")])

    # @case A repeated cross-file top-level @desc fails naming both files and lines even when the text is identical
    def test_cross_file_top_level_desc_repeat_fails_even_when_identical(self):
        errors = _validate([
            ("b.rs", "/// @topic Shared\n/// @desc Same\n#[test]\nfn b() {}\n"),
            ("a.rs", "/// @topic Shared\n/// @desc Same\n#[test]\nfn a() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("b.rs", 1, 'a.rs:1 vs b.rs:1: conflicting @desc for topic "Shared"')],
        )

    # @case A cross-file sub-topic @desc under the same top-level chain fails naming both files and lines even when the text is identical
    def test_cross_file_subtopic_desc_repeat_fails_even_when_identical(self):
        errors = _validate([
            ("a.rs", "/// @topic A\n\n/// @topic B\n/// @desc Same\n#[test]\nfn a() {}\n"),
            ("b.rs", "/// @topic A\n\n/// @topic B\n/// @desc Same\n#[test]\nfn b() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("b.rs", 3, 'a.rs:3 vs b.rs:3: conflicting @desc for topic "B"')],
        )

    # @case The same sub-topic title under a different top-level chain does not conflict
    def test_subtopic_desc_under_different_chains_does_not_fail(self):
        errors = _validate([
            ("a.rs", "/// @topic A\n\n/// @topic B\n/// @desc Same\n#[test]\nfn a() {}\n"),
            ("b.rs", "/// @topic C\n\n/// @topic B\n/// @desc Same\n#[test]\nfn b() {}\n"),
        ])
        self.assertEqual(errors, [])

    # @case An unknown tag fails at the block's line
    def test_unknown_tag_fails(self):
        errors = _validate([
            ("a.rs",
             "/// @topic T\n/// @category Cat\n/// @case A\n"
             "#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 1, "unknown @tag @category")],
        )

    # @case A header `@case` with no `@topic` in scope fails at the header's line
    def test_header_dangling_case_without_topic(self):
        errors = _validate([
            ("a.rs",
             "//! @case A\n"
             "/// @topic T\n/// @case B\n#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 1, "dangling @case without a resolved topic")],
        )

    # @case Two files' intro texts for the same top-level topic conflict at the later file
    def test_conflicting_intro_across_files(self):
        errors = _validate([
            ("b.rs",
             "//! @desc Second intro\n"
             "/// @topic Shared\n/// @case B\n#[test]\nfn second() {}\n"),
            ("a.rs",
             "//! @desc First intro\n"
             "/// @topic Shared\n/// @case A\n#[test]\nfn first() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("b.rs", 1, "conflicting file intro")],
        )

    # @case A repeated `@topic` title reuses the file's topic, so its `@desc` is not a second occurrence
    def test_repeated_topic_title_is_not_a_second_desc_occurrence(self):
        errors = _validate([
            ("a.rs",
             "/// @topic T\n/// @desc D\n/// @case A\n#[test]\nfn first() {}\n"
             "/// @topic T\n/// @case B\n#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(errors, [])

    # @case A nested topic's `@desc` describes that topic, not its parent
    def test_nested_topic_desc_does_not_conflict_with_parent(self):
        errors = _validate([
            ("a.rs",
             "/// @topic Parent\n/// @desc Parent desc\n/// @case A\n"
             "#[test]\nfn first() {}\n"
             "/// @topic Child\n/// @desc Child desc\n/// @case B\n"
             "#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(errors, [])

    # @case Validation errors are sorted by path then line on stderr, and nothing is written
    def test_validation_failure_sorted_and_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(tmp, {
                "b.rs": "/// @case B\n#[test]\nfn b() {}\n",
                "a.rs": "/// @case A\nfn helper() {}\n",
            })
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(
                result.stderr,
                "tests/a.rs:1: dangling @case without a resolved topic\n"
                "tests/b.rs:1: dangling @case without a resolved topic\n",
            )
            self.assertFalse((Path(tmp) / "fragments").exists())

    # @case A stale include and a duplicated include each fail the run
    def test_template_stale_and_duplicate_includes_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "catalog.adoc").write_text(
                "include::fragments/generated/fuse-filesystem.adoc[]\n"
                "include::fragments/generated/fuse-filesystem.adoc[]\n"
                "include::fragments/gone.adoc[]\n",
                encoding="utf-8",
            )
            result = _run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--template", "catalog.adoc"],
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("template has duplicate includes:", result.stderr)
            self.assertIn("template has stale includes:", result.stderr)
            self.assertFalse((Path(tmp) / "fragments").exists())

    # @case `--no-source-links` together with `--embed-source` fails with a clear error
    def test_no_source_links_with_embed_source_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--no-source-links", "--embed-source"],
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--no-source-links", result.stderr)
            self.assertIn("--embed-source", result.stderr)
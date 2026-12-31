# @topic CLI & Usage
# @desc tests2features generates a living AsciiDoc feature catalog
#   directly from annotated Rust and Python tests — without executing
#   your test suite. Point it at directories, globs, or single files; it
#   finds Rust and Python tests, validates, and writes header and part
#   fragments under an output directory — or nothing, if anything is
#   wrong. See the live feature catalog, which `tests2features` generates
#   from its own test suite.
#
# == Quickstart
#
# Annotate your tests with `@topic`, `@desc`, and `@case`, then point
# `tests2features` at your test directory:
#
# [source,sh]
# ----
# ./tests2features tests
# ----
#
# By default, this writes AsciiDoc topic fragments into `docs/generated/`,
# stamps `docs/revision.adoc`, and creates `docs/template.adoc` combining
# everything into a single document.
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tests2features.template import parse_includes

FIXTURE = """//! @topic Server lifecycle and configuration
//! @desc When the server stops, it cleanly unmounts all active FUSE
///   volumes so mount points are not left stale on the host filesystem.

/// @case Unmounts FUSE volumes during a normal shutdown
#[test]
fn test_umount_on_shutdown() { /* ... */ }

/// @case Unmounts FUSE volumes even if a client was parked mid-operation
#[test]
fn test_umount_on_shutdown_after_park() { /* ... */ }
"""
FUSE_FIXTURE = """//! @topic FUSE filesystem
//! @desc Clients mount remote volumes locally and access them with standard filesystem operations.

/// @topic Read and write files through the FUSE mount
/// @desc Clients can read existing files and write new data through
///   the local FUSE mount point across both Btrfs and Zfs storage backends.
/// @case Read files through the FUSE mount
#[test]
fn test_read() { /* ... */ }

/// @topic Read and write files through the FUSE mount
/// @case Write a file through the FUSE mount
#[test]
fn test_fuse_write() { /* ... */ }

/// @topic Cross-server file visibility and appending
/// @desc Changes written through one server are immediately visible to
///   other servers serving the same volume, allowing multi-node collaboration.
/// @case A file written via server 1 is readable from server 2
#[test]
fn test_fuse_write_server1_then_read_server2() { /* ... */ }

/// @topic Cross-server file visibility and appending
/// @case A file written via server 1 can be appended to from server 2
#[test]
fn test_fuse_write_server1_then_append_server2() { /* ... */ }
"""
FUSE_HEADER_GOLDEN = """== FUSE filesystem

Clients mount remote volumes locally and access them with standard filesystem operations.
"""
FUSE_PART_GOLDEN = """=== Read and write files through the FUSE mount

Clients can read existing files and write new data through
  the local FUSE mount point across both Btrfs and Zfs storage backends.

* Read files through the FUSE mount.footnote:[`tests/fuse_integration.rs`: L4]
* Write a file through the FUSE mount.footnote:[`tests/fuse_integration.rs`: L11]

==== Cross-server file visibility and appending

Changes written through one server are immediately visible to
  other servers serving the same volume, allowing multi-node collaboration.

* A file written via server 1 is readable from server 2.footnote:[`tests/fuse_integration.rs`: L16]
* A file written via server 1 can be appended to from server 2.footnote:[`tests/fuse_integration.rs`: L23]
"""

PY_FIXTURE = (ROOT / "tests" / "fixtures" / "python_annotations.py.txt").read_text(
    encoding="utf-8"
)
PY_VERBATIM_FIXTURE = """# @topic Python verbatim descriptions

# @topic Snippets in Python descriptions
# @desc Example:
#   ```python
#   def greet():
#       print("hi")
#   ```
# @case A Python case
def test_greet():
    pass
"""
PY_VERBATIM_PART_GOLDEN = (
    "=== Snippets in Python descriptions\n\n"
    "Example:\n"
    "  ```python\n"
    "  def greet():\n"
    "      print(\"hi\")\n"
    "  ```\n\n"
    "* A Python case.footnote:[`tests/py_verbatim.py`: L3]\n"
)
VERBATIM_FIXTURE = """//! @topic Verbatim descriptions
//! @desc Intro paragraph one.
//!
//! Intro paragraph two.

/// @topic Snippets in descriptions
/// @desc Example:
/// ```rust
/// fn main() {}
/// ```
/// @case A case continuing
///   across two lines
#[test]
fn test_verbatim() { /* ... */ }
"""
VERBATIM_HEADER_GOLDEN = (
    "== Verbatim descriptions\n\nIntro paragraph one.\n\nIntro paragraph two.\n"
)
VERBATIM_PART_GOLDEN = (
    "=== Snippets in descriptions\n\n"
    "Example:\n```rust\nfn main() {}\n```\n\n"
    "* A case continuing across two lines.footnote:[`tests/verbatim.rs`: L6]\n"
)
DUPLICATE_NAME_FIXTURE = """//! @topic Duplicate backings

/// @topic A feature backed by the same test name twice
/// @desc Both same-name backings are kept and listed in one footnote.
/// @case Repeated backing
#[test]
fn test_same_name() { /* ... */ }

/// @case Repeated backing
#[test]
fn test_same_name() { /* ... */ }
"""
DUPLICATE_NAME_PART_GOLDEN = """=== A feature backed by the same test name twice

Both same-name backings are kept and listed in one footnote.

* Repeated backing.footnote:[`tests/duplicate_name.rs`: L3; `tests/duplicate_name.rs`: L9]
"""
ZERO_FEATURE_TEMPLATE_GOLDEN = (
    "= Feature catalog\n:toc:\n:source-highlighter: highlight.js\n\n"
    "// The generator updates this file in place, adding missing\n"
    "// includes; your reordering is preserved.\n\n"
)
PY_PART_GOLDEN = """=== Python annotation parsing

Python files are parsed for # annotation blocks so the
  catalog covers Python suites as well as Rust ones.

* Module-level tests are recognised.footnote:[`tests/py_annotations.py`: L7]
* Class methods are recognised.footnote:[`tests/py_annotations.py`: L16]
"""
TEMPLATE_GOLDEN = """= Feature catalog
:toc:
:source-highlighter: highlight.js

// The generator updates this file in place, adding missing
// includes; your reordering is preserved.

include::generated/fuse-filesystem/header.adoc[]

include::generated/fuse-filesystem/tests/fuse_integration.adoc[]

include::generated/server-lifecycle-and-configuration/header.adoc[]

include::generated/server-lifecycle-and-configuration/tests/server_shutdown.adoc[]
"""
EMBED_APPENDIX_GOLDEN = """== Test sources

=== tests/fuse_integration.rs

link:https://example.com/repo/tests/fuse_integration.rs[tests/fuse_integration.rs]

[[src-tests-fuse_integration.rs-4]]
[source,rust]
----
/// @topic Read and write files through the FUSE mount
/// @desc Clients can read existing files and write new data through
///   the local FUSE mount point across both Btrfs and Zfs storage backends.
/// @case Read files through the FUSE mount
#[test]
fn test_read() { /* ... */ }
----

[[src-tests-fuse_integration.rs-11]]
[source,rust]
----
/// @topic Read and write files through the FUSE mount
/// @case Write a file through the FUSE mount
#[test]
fn test_fuse_write() { /* ... */ }
----

[[src-tests-fuse_integration.rs-16]]
[source,rust]
----
/// @topic Cross-server file visibility and appending
/// @desc Changes written through one server are immediately visible to
///   other servers serving the same volume, allowing multi-node collaboration.
/// @case A file written via server 1 is readable from server 2
#[test]
fn test_fuse_write_server1_then_read_server2() { /* ... */ }
----

[[src-tests-fuse_integration.rs-23]]
[source,rust]
----
/// @topic Cross-server file visibility and appending
/// @case A file written via server 1 can be appended to from server 2
#[test]
fn test_fuse_write_server1_then_append_server2() { /* ... */ }
----
"""


class TestIntegration(unittest.TestCase):
    def _run(self, tmp, files, extra=()):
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

    # @topic Run the generator
    # @desc A single `tests2features` invocation with positional inputs
    #   and `--output-dir` writes one header fragment per top-level topic
    #   and one part fragment per source file. It never runs your tests,
    #   writes nothing on failure, and `--base-url` makes footnote tests
    #   clickable.
    # @case A Rust fixture produces one header fragment and one part fragment, both golden
    def test_fuse_fixture_fragments_golden(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"fuse_integration.rs": FUSE_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            base = Path(tmp) / "fragments" / "generated" / "fuse-filesystem"
            self.assertEqual(
                (base / "header.adoc").read_bytes(),
                FUSE_HEADER_GOLDEN.encode("utf-8"),
            )
            self.assertEqual(
                (base / "tests" / "fuse_integration.adoc").read_bytes(),
                FUSE_PART_GOLDEN.encode("utf-8"),
            )

    # @topic Verbatim descriptions
    # @desc A multi-line `@desc` keeps its raw comment text — newlines and
    #   fenced snippets intact — from the `@desc` line to the next
    #   annotation, and a file-header intro uses the same mechanism.
    # @case A multi-line @desc with a snippet renders verbatim, a header intro is verbatim, and @case continuations still join with one space
    def test_multiline_desc_verbatim_and_case_joins(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"verbatim.rs": VERBATIM_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            base = Path(tmp) / "fragments" / "generated" / "verbatim-descriptions"
            self.assertEqual(
                (base / "header.adoc").read_bytes(),
                VERBATIM_HEADER_GOLDEN.encode("utf-8"),
            )
            self.assertEqual(
                (base / "tests" / "verbatim.adoc").read_bytes(),
                VERBATIM_PART_GOLDEN.encode("utf-8"),
            )

    # @topic Run the generator
    # @case A Python fixture produces the same fragment shape as a Rust one
    def test_python_fixture_fragment_golden(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"py_annotations.py": PY_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            base = Path(tmp) / "fragments" / "generated" / "catalog-generation"
            self.assertEqual(
                (base / "header.adoc").read_bytes(),
                ("== Catalog generation\n\n"
                 "The generator turns annotations into AsciiDoc.\n").encode("utf-8"),
            )
            self.assertEqual(
                (base / "tests" / "py_annotations.adoc").read_bytes(),
                PY_PART_GOLDEN.encode("utf-8"),
            )

    # @topic Run the generator
    # @case A Python fixture with an indented snippet inside a @desc renders it verbatim
    def test_python_fixture_indented_snippet_desc_verbatim(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"py_verbatim.py": PY_VERBATIM_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            part = (
                Path(tmp) / "fragments" / "generated"
                / "python-verbatim-descriptions" / "tests" / "py_verbatim.adoc"
            ).read_bytes()
            self.assertEqual(part, PY_VERBATIM_PART_GOLDEN.encode("utf-8"))

    # @topic Run the generator
    # @case A missing template is created at the default path with every header and part include in discovery order
    def test_template_created_at_default_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp,
                {"fuse_integration.rs": FUSE_FIXTURE, "server_shutdown.rs": FIXTURE},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                (Path(tmp) / "fragments" / "template.adoc").read_bytes(),
                TEMPLATE_GOLDEN.encode("utf-8"),
            )

    # @topic Run the generator
    # @case A template missing generated includes succeeds and the includes are inserted in place on disk
    def test_missing_includes_inserted_in_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "catalog.adoc").write_text(
                "= Feature catalog\n\n"
                "include::fragments/generated/fuse-filesystem/header.adoc[]\n",
                encoding="utf-8",
            )
            result = self._run(
                tmp,
                {"fuse_integration.rs": FUSE_FIXTURE, "server_shutdown.rs": FIXTURE},
                extra=["--template", "catalog.adoc"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            template_lines = (
                Path(tmp) / "catalog.adoc"
            ).read_text(encoding="utf-8").splitlines()
            includes = [
                line[len("include::"):-2]
                for line in template_lines
                if line.startswith("include::")
            ]
            self.assertEqual(includes, [
                "fragments/generated/fuse-filesystem/header.adoc",
                "fragments/generated/fuse-filesystem/tests/fuse_integration.adoc",
                "fragments/generated/server-lifecycle-and-configuration/header.adoc",
                "fragments/generated/server-lifecycle-and-configuration/tests/server_shutdown.adoc",
            ])
            self.assertTrue((Path(tmp) / "fragments").exists())

    # @topic Run the generator
    # @case Created templates and in-place inserts separate every include with a blank line
    def test_includes_separated_by_blank_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp,
                {"fuse_integration.rs": FUSE_FIXTURE, "server_shutdown.rs": FIXTURE},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            template_lines = (
                Path(tmp) / "fragments" / "template.adoc"
            ).read_text(encoding="utf-8").splitlines()
            include_indices = [
                idx
                for idx, line in enumerate(template_lines)
                if line.startswith("include::")
            ]
            self.assertEqual(len(include_indices), 4)
            for first, second in zip(include_indices, include_indices[1:]):
                self.assertEqual(
                    template_lines[first + 1:second], [""] * (second - first - 1)
                )

            with tempfile.TemporaryDirectory() as tmp2:
                (Path(tmp2) / "catalog.adoc").write_text(
                    "= Feature catalog\n\n"
                    "include::fragments/generated/fuse-filesystem/header.adoc[]\n",
                    encoding="utf-8",
                )
                result = self._run(
                    tmp2,
                    {"fuse_integration.rs": FUSE_FIXTURE, "server_shutdown.rs": FIXTURE},
                    extra=["--template", "catalog.adoc"],
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                inserted_lines = (
                    Path(tmp2) / "catalog.adoc"
                ).read_text(encoding="utf-8").splitlines()
                inserted = [
                    idx
                    for idx, line in enumerate(inserted_lines)
                    if line.startswith("include::")
                ][1:]
                self.assertEqual(len(inserted), 3)
                for idx in inserted:
                    self.assertEqual(inserted_lines[idx - 1], "")

    # @topic Run the generator
    # @case A stale include and a duplicated include each fail the run
    def test_template_stale_and_duplicate_includes_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "catalog.adoc").write_text(
                "include::fragments/generated/fuse-filesystem/header.adoc[]\n"
                "include::fragments/generated/fuse-filesystem/header.adoc[]\n"
                "include::fragments/gone/header.adoc[]\n",
                encoding="utf-8",
            )
            result = self._run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--template", "catalog.adoc"],
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("template has duplicate includes:", result.stderr)
            self.assertIn("template has stale includes:", result.stderr)
            self.assertFalse((Path(tmp) / "fragments").exists())

    # @topic Run the generator
    # @case Validation errors are sorted by path then line on stderr, and nothing is written
    def test_validation_failure_sorted_and_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {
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

    # @topic Run the generator
    # @case A run with no features succeeds and writes no fragments, only the template
    def test_zero_features_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"plain.rs": "#[test]\nfn plain() {}\n"})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                sorted(p.name for p in (Path(tmp) / "fragments").iterdir()),
                ["template.adoc"],
            )

    # @topic Run the generator
    # @case `--base-url` turns footnote entries inside a part into links to source lines
    def test_base_url_inside_part(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--base-url", "https://example.com/repo"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            part = (
                Path(tmp) / "fragments" / "generated" / "fuse-filesystem" / "tests"
                / "fuse_integration.adoc"
            ).read_text(encoding="utf-8")
            self.assertIn(
                "`tests/fuse_integration.rs`: "
                "link:https://example.com/repo/tests/fuse_integration.rs#L4[L4]",
                part,
            )

    # @topic Run the generator
    # @case Duplicate test names in one file keep both backings: one bullet lists both in its footnote
    def test_duplicate_test_names_keep_both_backings_in_one_footnote(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"duplicate_name.rs": DUPLICATE_NAME_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            part = (
                Path(tmp) / "fragments" / "generated" / "duplicate-backings" / "tests"
                / "duplicate_name.adoc"
            ).read_bytes()
            self.assertEqual(part, DUPLICATE_NAME_PART_GOLDEN.encode("utf-8"))

    # @topic Run the generator
    # @case A top-level topic description defined on a second file still counts for the shared header
    def test_topic_desc_on_second_file_counts_for_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {
                "a.rs": "//! @topic Shared\n"
                "/// @topic A topic\n/// @desc A desc.\n"
                "/// @case A\n#[test]\nfn a() {}\n",
                "b.rs": "//! @topic Shared\n"
                "//! @desc Shared intro from the second file.\n"
                "/// @topic A topic\n/// @desc A desc.\n"
                "/// @case B\n#[test]\nfn b() {}\n",
            })
            self.assertEqual(result.returncode, 0, result.stderr)
            header = (
                Path(tmp) / "fragments" / "generated" / "shared" / "header.adoc"
            ).read_bytes()
            self.assertEqual(
                header,
                ("== Shared\n\nShared intro from the second file.\n").encode("utf-8"),
            )

    # @topic Run the generator
    # @case Nested topic headings repeat across parts when files share a sub-topic
    def test_nested_topic_headings_repeat_across_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {
                "a.rs": "//! @topic Cats\n"
                "/// @topic Shared sub\n/// @case A\n#[test]\nfn a() {}\n"
                "\n/// @topic First\n/// @desc First feature.\n"
                "/// @case B\n#[test]\nfn b() {}\n",
                "b.rs": "//! @topic Cats\n"
                "/// @topic Shared sub\n/// @case C\n#[test]\nfn c() {}\n"
                "\n/// @topic Second\n/// @desc Second feature.\n"
                "/// @case D\n#[test]\nfn d() {}\n",
            })
            self.assertEqual(result.returncode, 0, result.stderr)
            base = Path(tmp) / "fragments" / "generated" / "cats" / "tests"
            self.assertEqual(
                (base / "a.adoc").read_bytes(),
                ("=== Shared sub\n\n* A.footnote:[`tests/a.rs`: L2]\n\n"
                 "==== First\n\nFirst feature.\n\n"
                 "* B.footnote:[`tests/a.rs`: L7]\n").encode("utf-8"),
            )
            self.assertEqual(
                (base / "b.adoc").read_bytes(),
                ("=== Shared sub\n\n* C.footnote:[`tests/b.rs`: L2]\n\n"
                 "==== Second\n\nSecond feature.\n\n"
                 "* D.footnote:[`tests/b.rs`: L7]\n").encode("utf-8"),
            )

    # @topic Run the generator
    # @case A zero-feature run creates the default template as a header-only skeleton
    def test_zero_features_template_skeleton(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"plain.rs": "#[test]\nfn plain() {}\n"})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                (Path(tmp) / "fragments" / "template.adoc").read_bytes(),
                ZERO_FEATURE_TEMPLATE_GOLDEN.encode("utf-8"),
            )

    # @topic Run the generator
    # @case `--embed-source` links backings inline as numbered anchor links
    def test_embed_source_links_are_inline_check_mark_anchor_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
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

    # @topic Run the generator
    # @case `--embed-source` writes a test sources appendix and appends its include last
    def test_embed_source_appendix_fragment_and_template_include(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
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

    # @topic Run the generator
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
            result = self._run(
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

    # @topic Run the generator
    # @case The appendix include is inserted after existing includes in an in-place template
    def test_embed_source_appendix_include_inserted_after_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "catalog.adoc").write_text(
                "= Feature catalog\n\n"
                "include::fragments/generated/fuse-filesystem/header.adoc[]\n",
                encoding="utf-8",
            )
            result = self._run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--embed-source", "--template", "catalog.adoc"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            includes = [
                line[len("include::"):-2]
                for line in (Path(tmp) / "catalog.adoc")
                .read_text(encoding="utf-8").splitlines()
                if line.startswith("include::")
            ]
            self.assertEqual(includes[-1], "fragments/generated/test-sources.adoc")

    # @topic Run the generator
    # @case The revision stamp fragment carries the git describe output on its Revision line
    def test_revision_stamp_fragment(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            fixture_dir = Path(tmp) / "tests"
            fixture_dir.mkdir()
            (fixture_dir / "fuse_integration.rs").write_text(
                FUSE_FIXTURE, encoding="utf-8"
            )
            subprocess.run(["git", "add", "-A"], cwd=tmp, check=True)
            subprocess.run(
                ["git", "-c", "user.email=catalog@example.com",
                 "-c", "user.name=Catalog", "commit", "-qm", "stamp"],
                cwd=tmp, check=True,
            )
            subprocess.run(["git", "tag", "v1"], cwd=tmp, check=True)
            describe = subprocess.run(
                ["git", "describe", "--tags", "--always"],
                cwd=tmp, capture_output=True, text=True, check=True,
            ).stdout.strip()
            result = self._run(tmp, {"fuse_integration.rs": FUSE_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            stamp = (Path(tmp) / "fragments" / "revision.adoc").read_text(
                encoding="utf-8"
            )
            self.assertTrue(stamp.startswith("Revision:"), stamp)
            self.assertEqual(stamp, "Revision: %s\n" % describe)

    # @topic Run the generator
    # @case --no-revision writes an empty revision fragment and no Revision line in standalone output
    def test_no_revision_flag_omits_revision_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--no-revision", "--standalone"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            fragment = (Path(tmp) / "fragments" / "revision.adoc").read_text(
                encoding="utf-8"
            )
            self.assertEqual(fragment, "")
            readme = (Path(tmp) / "README.adoc").read_text(encoding="utf-8")
            self.assertNotIn("Revision:", readme)

    # @topic Run the generator
    # @case A rerun deletes the generated directory's contents before writing, so stale fragments do not survive
    def test_rerun_clears_generated_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"fuse_integration.rs": FUSE_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            (Path(tmp) / "fragments" / "generated" / "stale").mkdir()
            (Path(tmp) / "fragments" / "generated" / "stale" / "old.adoc").write_text(
                "stale", encoding="utf-8"
            )
            result = self._run(tmp, {"fuse_integration.rs": FUSE_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                sorted(
                    p.relative_to(Path(tmp) / "fragments" / "generated").as_posix()
                    for p in (Path(tmp) / "fragments" / "generated").rglob("*.adoc")
                ),
                ["fuse-filesystem/header.adoc", "fuse-filesystem/tests/fuse_integration.adoc"],
            )

    # @topic Run the generator
    # @case `--standalone` with no path flattens the template into a self-contained README.adoc at the repo root
    def test_standalone_default_path_writes_self_contained_readme(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE}, extra=["--standalone"]
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            readme = (Path(tmp) / "README.adoc").read_text(encoding="utf-8")
            self.assertNotIn("include::", readme)
            self.assertIn("== FUSE filesystem", readme)
            self.assertIn(
                "Clients mount remote volumes locally and access them with "
                "standard filesystem operations.",
                readme,
            )
            self.assertIn(
                "* Read files through the FUSE mount.footnote:["
                "`tests/fuse_integration.rs`: L4]",
                readme,
            )

    # @topic Run the generator
    # @case `--standalone <PATH>` writes the flattened file to the given path instead
    def test_standalone_custom_path_overrides_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp,
                {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--standalone", "docs/site/readme.adoc"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            flattened = Path(tmp) / "docs" / "site" / "readme.adoc"
            self.assertTrue(flattened.exists())
            self.assertNotIn("include::", flattened.read_text(encoding="utf-8"))
            self.assertFalse((Path(tmp) / "README.adoc").exists())

    # @topic Run the generator
    # @case `--no-source-links` keeps prose and bullets but drops footnotes and anchor links
    def test_no_source_links_suppresses_footnotes_and_anchor_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp,
                {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--no-source-links", "--base-url", "https://example.com/repo"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            part = (
                Path(tmp) / "fragments" / "generated" / "fuse-filesystem" / "tests"
                / "fuse_integration.adoc"
            ).read_text(encoding="utf-8")
            self.assertIn("* Read files through the FUSE mount.\n", part)
            self.assertIn(
                "Clients can read existing files and write new data through",
                part,
            )
            self.assertNotIn("footnote:[", part)
            self.assertNotIn("link:", part)

    # @topic Run the generator
    # @case `--no-source-links` together with `--embed-source` fails with a clear error
    def test_no_source_links_with_embed_source_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp,
                {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--no-source-links", "--embed-source"],
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--no-source-links", result.stderr)
            self.assertIn("--embed-source", result.stderr)

    # @topic Run the generator
    # @case `--output-dir` defaults to docs, and the removed --template-output flag is rejected
    def test_output_dir_defaults_to_docs_and_template_output_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture_dir = Path(tmp) / "tests"
            fixture_dir.mkdir()
            (fixture_dir / "fuse_integration.rs").write_text(
                FUSE_FIXTURE, encoding="utf-8"
            )
            result = subprocess.run(
                [str(ROOT / "tests2features"), "tests"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(
                (Path(tmp) / "docs" / "generated" / "fuse-filesystem" / "header.adoc").exists()
            )
            self.assertTrue((Path(tmp) / "docs" / "template.adoc").exists())
            result = subprocess.run(
                [str(ROOT / "tests2features"), "tests", "--template-output", "x.adoc"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unrecognized arguments", result.stderr)

    # @topic Run the generator
    # @case The committed template lists the four reader-order topics in journey order, and the first header fragment carries the shell prose
    def test_committed_catalog_is_reader_ordered_with_shell_prose_first(self):
        root = Path(__file__).resolve().parents[1]
        includes = parse_includes(
            (root / "docs" / "template.adoc").read_text(encoding="utf-8")
        )
        headers = [i for i in includes if i.endswith("/header.adoc")]
        self.assertEqual(headers, [
            "generated/cli-usage/header.adoc",
            "generated/annotating-tests/header.adoc",
            "generated/output-templates/header.adoc",
            "generated/validation/header.adoc",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [str(ROOT / "tests2features"), "tests", "--output-dir", tmp],
                cwd=root, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            first = (Path(tmp) / headers[0]).read_text(encoding="utf-8")
        self.assertTrue(first.startswith("== CLI & Usage\n\n"))
        self.assertIn("./tests2features tests", first)
        self.assertIn("== Quickstart", first)


if __name__ == "__main__":
    unittest.main()
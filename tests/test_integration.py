# @topic CLI & Usage
# @desc [source,text]
# ----
# tests2features INPUTS... [OPTIONS]
#
#   --output-dir DIR      fragment output directory (default: docs)
#   --template PATH       template to update in place
#                         (default: <output-dir>/template.adoc)
#   --base-url URL        base URL for footnote source links (default: none)
#   --embed-source        embed test sources in an appendix and anchor-link
#                         footnotes (default: off)
#   --standalone [PATH]   also flatten template and fragments into one
#                         self-contained file (default: README.adoc)
#   --no-source-links     emit prose and bullets with no footnotes, anchor
#                         links, or appendix (default: off)
#   --no-revision         write an empty revision fragment instead of the
#                         git describe stamp (default: off)
# ----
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

=== Cross-server file visibility and appending

Changes written through one server are immediately visible to
other servers serving the same volume, allowing multi-node collaboration.

* A file written via server 1 is readable from server 2.footnote:[`tests/fuse_integration.rs`: L16]
* A file written via server 1 can be appended to from server 2.footnote:[`tests/fuse_integration.rs`: L23]
"""

PY_FIXTURE = (ROOT / "tests" / "fixtures" / "python_annotations.py.txt").read_text(
    encoding="utf-8"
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
                "\n    /// @topic First\n/// @desc First feature.\n"
                "/// @case B\n#[test]\nfn b() {}\n",
                "b.rs": "//! @topic Cats\n"
                "/// @topic Shared sub\n/// @case C\n#[test]\nfn c() {}\n"
                "\n    /// @topic Second\n/// @desc Second feature.\n"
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
    # @case One file with two distinct level-0 topic roots produces one part file per root
    def test_two_level_zero_roots_in_one_file_produce_two_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"tworoots.rs": (
                "/// @topic Alpha\n/// @case A\n#[test]\nfn a() {}\n"
                "/// @topic Beta\n/// @case B\n#[test]\nfn b() {}\n"
            )})
            self.assertEqual(result.returncode, 0, result.stderr)
            base = Path(tmp) / "fragments" / "generated"
            self.assertEqual(
                (base / "alpha" / "header.adoc").read_text(encoding="utf-8"),
                "== Alpha\n",
            )
            self.assertEqual(
                (base / "beta" / "header.adoc").read_text(encoding="utf-8"),
                "== Beta\n",
            )
            self.assertTrue((base / "alpha" / "tests" / "tworoots.adoc").exists())
            self.assertTrue((base / "beta" / "tests" / "tworoots.adoc").exists())

    # @topic Run the generator
    # @case The header topic is never reset by a same-level @topic; both topics nest under it
    def test_header_topic_never_reset_by_same_level_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"header.rs": (
                "//! @topic Header topic\n"
                "/// @topic First\n/// @case A\n#[test]\nfn a() {}\n"
                "/// @topic Second\n/// @case B\n#[test]\nfn b() {}\n"
            )})
            self.assertEqual(result.returncode, 0, result.stderr)
            part = (
                Path(tmp) / "fragments" / "generated" / "header-topic" / "tests"
                / "header.adoc"
            ).read_bytes()
            self.assertEqual(
                part,
                ("=== First\n\n* A.footnote:[`tests/header.rs`: L2]\n\n"
                 "=== Second\n\n* B.footnote:[`tests/header.rs`: L6]\n").encode("utf-8"),
            )

    # @topic Run the generator
    # @case Decreasing indentation re-attaches a topic to the last enclosing topic, not a deeper sibling
    def test_shallower_level_re_attaches_to_last_enclosing_topic(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"attach.rs": (
                "//! @topic Root\n"
                "    /// @topic Deep\n/// @case A\n#[test]\nfn a() {}\n"
                "\n  /// @topic Mid\n\n    /// @topic Reattached\n/// @case B\n#[test]\nfn b() {}\n"
            )})
            self.assertEqual(result.returncode, 0, result.stderr)
            root_part = (
                Path(tmp) / "fragments" / "generated" / "root" / "tests"
                / "attach.adoc"
            ).read_bytes()
            self.assertEqual(
                root_part,
                ("=== Deep\n\n* A.footnote:[`tests/attach.rs`: L2]\n\n"
                 "=== Mid\n\n==== Reattached\n\n"
                 "* B.footnote:[`tests/attach.rs`: L9]\n").encode("utf-8"),
            )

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

    def test_committed_catalog_is_reader_ordered_with_shell_prose_first(self):
        root = Path(__file__).resolve().parents[1]
        template = (root / "docs" / "template.adoc").read_text(encoding="utf-8")
        includes = parse_includes(template)
        headers = [i for i in includes if i.endswith("/header.adoc")]
        self.assertEqual(headers, [
            "generated/cli-usage/header.adoc",
            "generated/annotating-tests/header.adoc",
            "generated/output-templates/header.adoc",
            "generated/validation/header.adoc",
        ])
        self.assertIn("./tests2features tests", template)
        self.assertIn("== Quickstart", template)

    # @topic Verbatim descriptions
    # @desc A multi-line `@desc` keeps its raw comment text — newlines and
    #   fenced snippets intact — from the `@desc` line to the next
    #   annotation, and a file-header intro uses the same mechanism.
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


PY_VERBATIM_FIXTURE = """# @topic Python verbatim descriptions

# @topic Snippets in Python descriptions
# @desc [source,python]
#   ----
#   def greet():
#       print("hi")
#   ----
def test_greet():
    pass
"""
PY_VERBATIM_PART_GOLDEN = (
    "=== Snippets in Python descriptions\n\n"
    "[source,python]\n"
    "----\n"
    "def greet():\n"
    "    print(\"hi\")\n"
    "----\n"
)


if __name__ == "__main__":
    unittest.main()
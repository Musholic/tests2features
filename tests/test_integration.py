# @category Generating the catalog
# @category_desc One small command turns a tree of annotated tests into
#   AsciiDoc. Point it at directories, globs, or single files; it finds
#   Rust and Python tests, validates, and writes one deterministic catalog
#   — or nothing, if anything is wrong.
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = """//! @category Server lifecycle and configuration
//! @subcategory Graceful shutdown
//! @feature Clean unmount of FUSE volumes on shutdown
//! @description When the server stops, it cleanly unmounts all active FUSE
//!   volumes so mount points are not left stale on the host filesystem.

/// @case Unmounts FUSE volumes during a normal shutdown
#[test]
fn test_umount_on_shutdown() { /* ... */ }

/// @case Unmounts FUSE volumes even if a client was parked mid-operation
#[test]
fn test_umount_on_shutdown_after_park() { /* ... */ }
"""
GOLDEN = """== Server lifecycle and configuration

=== Graceful shutdown

==== Clean unmount of FUSE volumes on shutdown

When the server stops, it cleanly unmounts all active FUSE volumes so mount points are not left stale on the host filesystem.

* Unmounts FUSE volumes during a normal shutdown.footnote:[`tests/server_shutdown.rs`: `test_umount_on_shutdown`]
* Unmounts FUSE volumes even if a client was parked mid-operation.footnote:[`tests/server_shutdown.rs`: `test_umount_on_shutdown_after_park`]
"""


FUSE_FIXTURE = """//! @category FUSE filesystem
//! @category_desc Clients mount remote volumes locally and access them with standard filesystem operations.

/// @feature Read and write files through the FUSE mount
/// @description Clients can read existing files and write new data through
///   the local FUSE mount point across both Btrfs and Zfs storage backends.
/// @case Read files through the FUSE mount
#[test]
fn test_read() { /* ... */ }

/// @feature Read and write files through the FUSE mount
/// @case Write a file through the FUSE mount
#[test]
fn test_fuse_write() { /* ... */ }

/// @feature Cross-server file visibility and appending
/// @description Changes written through one server are immediately visible to
///   other servers serving the same volume, allowing multi-node collaboration.
/// @case A file written via server 1 is readable from server 2
#[test]
fn test_fuse_write_server1_then_read_server2() { /* ... */ }

/// @feature Cross-server file visibility and appending
/// @case A file written via server 1 can be appended to from server 2
#[test]
fn test_fuse_write_server1_then_append_server2() { /* ... */ }
"""
FUSE_GOLDEN = """== FUSE filesystem

Clients mount remote volumes locally and access them with standard filesystem operations.

=== Cross-server file visibility and appending

Changes written through one server are immediately visible to other servers serving the same volume, allowing multi-node collaboration.

* A file written via server 1 can be appended to from server 2.footnote:[`tests/fuse_integration.rs`: `test_fuse_write_server1_then_append_server2`]
* A file written via server 1 is readable from server 2.footnote:[`tests/fuse_integration.rs`: `test_fuse_write_server1_then_read_server2`]

=== Read and write files through the FUSE mount

Clients can read existing files and write new data through the local FUSE mount point across both Btrfs and Zfs storage backends.

* Read files through the FUSE mount.footnote:[`tests/fuse_integration.rs`: `test_read`]
* Write a file through the FUSE mount.footnote:[`tests/fuse_integration.rs`: `test_fuse_write`]
"""


PY_FIXTURE = (ROOT / "tests" / "fixtures" / "python_annotations.py.txt").read_text(
    encoding="utf-8"
)
PY_GOLDEN = """== Catalog generation

The generator turns annotations into AsciiDoc.

=== Python annotation parsing

Python files are parsed for # annotation blocks so the catalog covers Python suites as well as Rust ones.

* Class methods are recognised.footnote:[`tests/py_annotations.py`: `test_method`]
* Module-level tests are recognised.footnote:[`tests/py_annotations.py`: `test_module_level`]
"""


class TestIntegration(unittest.TestCase):
    def _run(self, tmp, files, extra=()):
        fixture_dir = Path(tmp) / "tests"
        fixture_dir.mkdir()
        for name, content in files.items():
            (fixture_dir / name).write_text(content, encoding="utf-8")
        return subprocess.run(
            [str(ROOT / "tests2features"), "tests", *extra,
             "--output", "features.adoc"],
            cwd=tmp,
            capture_output=True,
            text=True,
        )

    # @feature Run the generator
    # @description A single `tests2features` invocation with positional inputs
    #   and `--output` renders the catalog. It never runs your tests, writes
    #   nothing on validation failure, and produces an empty file for an
    #   empty input set. `--base-url` makes footnote tests clickable links
    #   into the source.
    # @case A Rust fixture with a category-only header renders both features as golden AsciiDoc
    def test_fuse_fixture_golden(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"fuse_integration.rs": FUSE_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                (Path(tmp) / "features.adoc").read_bytes(),
                FUSE_GOLDEN.encode("utf-8"),
            )

    # @feature Run the generator
    # @case Combined runs sort categories alphabetically — FUSE before server lifecycle
    def test_combined_run_fuse_sorts_before_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {
                "fuse_integration.rs": FUSE_FIXTURE,
                "server_shutdown.rs": FIXTURE,
            })
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            out = (Path(tmp) / "features.adoc").read_text(encoding="utf-8")
            self.assertLess(out.index("== FUSE filesystem"),
                            out.index("== Server lifecycle and configuration"))

    # @feature Run the generator
    # @case Unannotated tests are ignored, and a run with no features writes an empty file successfully
    def test_zero_features_writes_empty_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"plain.rs": "#[test]\nfn plain() {}\n"})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual((Path(tmp) / "features.adoc").read_bytes(), b"")

    # @feature Run the generator
    # @case Errors are sorted by path then line on stderr, exit non-zero, and nothing is written
    def test_validation_failure_sorted_and_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {
                "b.rs": "/// @case B\n#[test]\nfn b() {}\n",
                "a.rs": "/// @case A\nfn helper() {}\n",
            })
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(
                result.stderr,
                "tests/a.rs:1: annotation block is not directly above a test\n"
                "tests/b.rs:1: dangling @case without a resolved feature\n",
            )
            self.assertFalse((Path(tmp) / "features.adoc").exists())

    # @feature Run the generator
    # @case A Python fixture renders the same golden AsciiDoc shape as a Rust one
    def test_python_fixture_golden(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(tmp, {"py_annotations.py": PY_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                (Path(tmp) / "features.adoc").read_bytes(),
                PY_GOLDEN.encode("utf-8"),
            )

    # @feature Run the generator
    # @case Python validation failures also write nothing
    def test_python_validation_failure_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp, {"py_fail.py": "x = 1\n# @case Orphan\ndef test_t():\n    pass\n"}
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(
                result.stderr,
                "tests/py_fail.py:2: dangling @case without a resolved feature\n",
            )
            self.assertFalse((Path(tmp) / "features.adoc").exists())

    # @feature Run the generator
    # @case The CLI's `--base-url` flag turns footnote entries into links to source lines end to end
    def test_base_url_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self._run(
                tmp, {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--base-url", "https://example.com/repo"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            out = (Path(tmp) / "features.adoc").read_text(encoding="utf-8")
            self.assertIn("link:https://example.com/repo/tests/fuse_integration.rs#L9[`test_read`]", out)
            self.assertIn("link:https://example.com/repo/tests/fuse_integration.rs#L14[`test_fuse_write`]", out)

    # @feature Run the generator
    # @case A header defining category, subcategory, feature, and description renders nested headings with case bullets
    def test_server_shutdown_fixture_golden(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture_dir = Path(tmp) / "tests"
            fixture_dir.mkdir()
            (fixture_dir / "server_shutdown.rs").write_text(FIXTURE, encoding="utf-8")
            result = subprocess.run(
                [str(ROOT / "tests2features"), "tests", "--output", "features.adoc"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                (Path(tmp) / "features.adoc").read_bytes(),
                GOLDEN.encode("utf-8"),
            )

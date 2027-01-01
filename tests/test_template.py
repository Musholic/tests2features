# @topic Output & Templates
# @desc The committed template holds only the document header and the
#   include list in reader order; the generator slugifies topic titles
#   into directory names and inserts missing includes at category
#   anchors, preserving your ordering.
"""Unit seam: template slugification and diff insertion positions."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.template import _insertion_lines, slugify
from test_integration import (
    FIXTURE,
    FUSE_CROSS_SERVER_GOLDEN,
    FUSE_FIXTURE,
    FUSE_HEADER_GOLDEN,
    FUSE_READ_WRITE_GOLDEN,
    TEMPLATE_GOLDEN,
    ZERO_FEATURE_TEMPLATE_GOLDEN,
)

ROOT = Path(__file__).resolve().parents[1]

TEMPLATE = """= T

include::cat-a.adoc[]
include::cat-a/part1.adoc[]
include::cat-b.adoc[]
"""
EXPECTED = [
    ("cat-a", "cat-a.adoc"),
    ("cat-a", "cat-a/part1.adoc"),
    ("cat-a", "cat-a/part2.adoc"),
    ("cat-b", "cat-b.adoc"),
    ("cat-b", "cat-b/part2.adoc"),
    ("cat-c", "cat-c.adoc"),
    (None, "generated/test-sources.adoc"),
    (None, "revision.adoc"),
]

TRAILING_TEMPLATE = TEMPLATE + "include::revision.adoc[]\n"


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


class TestSlugify(unittest.TestCase):
    # @topic Slugifying topic titles
    # @case Topic titles slugify to directory names: lowercase, hyphens for spaces, punctuation dropped
    def test_slugify(self):
        self.assertEqual(slugify("FUSE filesystem"), "fuse-filesystem")
        self.assertEqual(
            slugify("Server lifecycle and configuration"),
            "server-lifecycle-and-configuration",
        )
        self.assertEqual(slugify("A__B!!  C"), "a-b-c")


class TestInsertionLines(unittest.TestCase):
    # @topic Inserting missing includes
    # @case A missing include of an existing category lands after that category's last include
    def test_same_category_anchor_is_after_last_include_of_category(self):
        missing = ["cat-a/part2.adoc"]
        self.assertEqual(
            _insertion_lines(TEMPLATE.splitlines(), EXPECTED, missing), [4]
        )

    # @case A brand-new category falls back to after the last include overall
    def test_new_category_falls_back_after_last_include_overall(self):
        missing = ["cat-c.adoc"]
        self.assertEqual(
            _insertion_lines(TEMPLATE.splitlines(), EXPECTED, missing), [5]
        )

    # @case A template with no includes falls back to the end of the document
    def test_no_includes_falls_back_to_end_of_document(self):
        lines = ["= T", ""]
        missing = ["cat-a.adoc"]
        self.assertEqual(_insertion_lines(lines, EXPECTED, missing), [2])

    # @case A missing revision include lands at the end of the document
    def test_missing_revision_lands_at_end_of_document(self):
        missing = ["revision.adoc"]
        self.assertEqual(
            _insertion_lines(TEMPLATE.splitlines(), EXPECTED, missing), [5]
        )

    # @case A missing test-sources include lands before an existing revision include
    def test_missing_test_sources_lands_before_existing_revision(self):
        missing = ["generated/test-sources.adoc"]
        self.assertEqual(
            _insertion_lines(TRAILING_TEMPLATE.splitlines(), EXPECTED, missing), [5]
        )


class TestGeneratedFilesAndLayout(unittest.TestCase):
    # @topic Generated files & layout
    # @case A Rust fixture produces one fragment per topic, all golden
    def test_fuse_fixture_fragments_golden(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(tmp, {"fuse_integration.rs": FUSE_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            base = Path(tmp) / "fragments" / "generated"
            self.assertEqual(
                (base / "fuse-filesystem.adoc").read_bytes(),
                FUSE_HEADER_GOLDEN.encode("utf-8"),
            )
            self.assertEqual(
                (base / "fuse-filesystem" / "read-and-write-files-through-the-fuse-mount.adoc").read_bytes(),
                FUSE_READ_WRITE_GOLDEN.encode("utf-8"),
            )
            self.assertEqual(
                (base / "fuse-filesystem" / "cross-server-file-visibility-and-appending.adoc").read_bytes(),
                FUSE_CROSS_SERVER_GOLDEN.encode("utf-8"),
            )

    # @case A run with no features succeeds and writes no fragments, only the template
    def test_zero_features_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(tmp, {"plain.rs": "#[test]\nfn plain() {}\n"})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                sorted(p.name for p in (Path(tmp) / "fragments").iterdir()),
                ["template.adoc"],
            )

    # @case A rerun deletes the generated directory's contents before writing, so stale fragments do not survive
    def test_rerun_clears_generated_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(tmp, {"fuse_integration.rs": FUSE_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            (Path(tmp) / "fragments" / "generated" / "stale").mkdir()
            (Path(tmp) / "fragments" / "generated" / "stale" / "old.adoc").write_text(
                "stale", encoding="utf-8"
            )
            result = _run(tmp, {"fuse_integration.rs": FUSE_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                sorted(
                    p.relative_to(Path(tmp) / "fragments" / "generated").as_posix()
                    for p in (Path(tmp) / "fragments" / "generated").rglob("*.adoc")
                ),
                ["fuse-filesystem.adoc",
                 "fuse-filesystem/cross-server-file-visibility-and-appending.adoc",
                 "fuse-filesystem/read-and-write-files-through-the-fuse-mount.adoc"],
            )


class TestTemplateMerging(unittest.TestCase):
    # @topic Template merging
    # @case A missing template is created at the default path with every topic include in discovery order
    def test_template_created_at_default_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(
                tmp,
                {"fuse_integration.rs": FUSE_FIXTURE, "server_shutdown.rs": FIXTURE},
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                (Path(tmp) / "fragments" / "template.adoc").read_bytes(),
                TEMPLATE_GOLDEN.encode("utf-8"),
            )

    # @case A template missing generated includes succeeds and the includes are inserted in place on disk
    def test_missing_includes_inserted_in_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "catalog.adoc").write_text(
                "= Feature catalog\n\n"
                "include::fragments/generated/fuse-filesystem.adoc[]\n",
                encoding="utf-8",
            )
            result = _run(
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
                "fragments/generated/fuse-filesystem.adoc",
                "fragments/generated/fuse-filesystem/read-and-write-files-through-the-fuse-mount.adoc",
                "fragments/generated/fuse-filesystem/cross-server-file-visibility-and-appending.adoc",
                "fragments/generated/server-lifecycle-and-configuration.adoc",
            ])
            self.assertTrue((Path(tmp) / "fragments").exists())

    # @case Created templates and in-place inserts separate every include with a blank line
    def test_includes_separated_by_blank_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(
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
                    "include::fragments/generated/fuse-filesystem.adoc[]\n",
                    encoding="utf-8",
                )
                result = _run(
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

    # @case A zero-feature run creates the default template as a header-only skeleton
    def test_zero_features_template_skeleton(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(tmp, {"plain.rs": "#[test]\nfn plain() {}\n"})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            self.assertEqual(
                (Path(tmp) / "fragments" / "template.adoc").read_bytes(),
                ZERO_FEATURE_TEMPLATE_GOLDEN.encode("utf-8"),
            )

    # @case The appendix include is inserted after existing includes in an in-place template
    def test_embed_source_appendix_include_inserted_after_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "catalog.adoc").write_text(
                "= Feature catalog\n\n"
                "include::fragments/generated/fuse-filesystem.adoc[]\n",
                encoding="utf-8",
            )
            result = _run(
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


class TestStandaloneAndRevisionOutput(unittest.TestCase):
    # @topic Standalone & revision output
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
            result = _run(tmp, {"fuse_integration.rs": FUSE_FIXTURE})
            self.assertEqual(result.returncode, 0, result.stderr)
            stamp = (Path(tmp) / "fragments" / "revision.adoc").read_text(
                encoding="utf-8"
            )
            self.assertTrue(stamp.startswith("Revision:"), stamp)
            self.assertEqual(stamp, "Revision: %s\n" % describe)

    # @case --no-revision writes an empty revision fragment and no Revision line in standalone output
    def test_no_revision_flag_omits_revision_stamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(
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

    # @case `--standalone` with no path flattens the template into a self-contained README.adoc at the repo root
    def test_standalone_default_path_writes_self_contained_readme(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(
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

    # @case `--standalone <PATH>` writes the flattened file to the given path instead
    def test_standalone_custom_path_overrides_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _run(
                tmp,
                {"fuse_integration.rs": FUSE_FIXTURE},
                extra=["--standalone", "docs/site/readme.adoc"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            flattened = Path(tmp) / "docs" / "site" / "readme.adoc"
            self.assertTrue(flattened.exists())
            self.assertNotIn("include::", flattened.read_text(encoding="utf-8"))
            self.assertFalse((Path(tmp) / "README.adoc").exists())


if __name__ == "__main__":
    unittest.main()
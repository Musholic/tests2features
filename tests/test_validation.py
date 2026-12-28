# @category Validation
# @category_desc Validation checks annotations before anything is written.
# @feature Annotation validation
# @description Features need categories and descriptions, tags without a
#   feature dangle, and conflicting values report at the later occurrence.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing import parse_text
from tests2features.validation import validate_files


def _validate(pairs):
    return validate_files([(path, parse_text(text)) for path, text in pairs])


class TestValidation(unittest.TestCase):
    # @case A feature without a category errors at the block line
    def test_missing_category_at_block_line(self):
        errors = _validate([
            ("a.rs",
             "/// @feature F\n/// @description D\n/// @case A\n"
             "#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 1, 'feature "F" has no resolved category')],
        )

    # @case A feature without a description errors at its first backing
    def test_missing_description_at_first_backing_block(self):
        errors = _validate([
            ("a.rs",
             "//! @category Cat\n"
             "/// @feature F\n/// @case A\n#[test]\nfn first() {}\n"
             "/// @feature F\n/// @case B\n#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 2, 'feature "F" has no description')],
        )

    # @case Header descriptions count for backing tests
    def test_header_description_counts_for_backing_test(self):
        errors = _validate([
            ("a.rs",
             "//! @category Cat\n//! @feature F\n//! @description D\n"
             "/// @case A\n#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(errors, [])

    # @case A category without a feature dangles
    def test_dangling_category(self):
        errors = _validate([
            ("a.rs",
             "/// @category Cat\n#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 1, "dangling @category without a resolved feature")],
        )

    # @case A description without a feature dangles
    def test_dangling_description(self):
        errors = _validate([
            ("a.rs",
             "/// @description D\n#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 1, "dangling @description without a resolved feature")],
        )

    # @case Header features make own tags non-dangling
    def test_header_feature_makes_own_category_and_description_non_dangling(self):
        errors = _validate([
            ("a.rs",
             "//! @category Cat\n//! @feature F\n"
             "/// @category Other\n/// @description D\n/// @case A\n"
             "#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(errors, [])

    # @case A case without a feature dangles
    def test_dangling_case(self):
        errors = _validate([
            ("a.rs",
             "/// @case A\n#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 1, "dangling @case without a resolved feature")],
        )

    # @case Conflicting category descriptions report at the later block
    def test_conflicting_category_desc_at_later_sorted_block(self):
        # Input order is b then a; sorted-path first-seen reports at b.
        errors = _validate([
            ("b.rs",
             "//! @category Cat\n//! @category_desc Second\n"
             "/// @feature F\n/// @case B\n#[test]\nfn second() {}\n"),
            ("a.rs",
             "//! @category Cat\n//! @category_desc First\n"
             "/// @feature F\n/// @description D\n/// @case A\n"
             "#[test]\nfn first() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("b.rs", 1, 'conflicting @category_desc for category "Cat"')],
        )

    # @case Equal category descriptions after normalisation do not conflict
    def test_category_desc_same_after_whitespace_normalisation(self):
        errors = _validate([
            ("a.rs",
             "//! @category Cat\n//! @category_desc First\n"
             "/// @feature F\n/// @description D\n/// @case A\n"
             "#[test]\nfn first() {}\n"),
            ("b.rs",
             "//! @category Cat\n//! @category_desc   First\n"
             "/// @feature F\n/// @case B\n#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(errors, [])

    # @case Header feature descriptions resolve across files
    def test_header_feature_description_without_category_resolves_across_files(self):
        errors = _validate([
            ("a.rs",
             "//! @feature F\n//! @description Header desc\n"),
            ("b.rs",
             "/// @category Cat\n/// @feature F\n/// @case A\n"
             "#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(errors, [])

    # @case Conflicting descriptions report at the later block
    def test_conflicting_description_at_later_block(self):
        errors = _validate([
            ("a.rs",
             "//! @category Cat\n//! @feature F\n//! @description First\n"
             "/// @case A\n#[test]\nfn first() {}\n"),
            ("b.rs",
             "//! @category Cat\n"
             "/// @feature F\n/// @description Second\n/// @case B\n"
             "#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("b.rs", 2, 'conflicting @description for feature "F"')],
        )

    # @case Header-only descriptions conflict with test descriptions
    def test_header_only_description_conflicts_with_tests_own_description(self):
        errors = _validate([
            ("a.rs",
             "//! @category Cat\n//! @description Header desc\n"
             "/// @feature F\n/// @description Test desc\n/// @case A\n"
             "#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 3, 'conflicting @description for feature "F"')],
        )

    # @case Header-only category descriptions conflict with test ones
    def test_header_only_category_desc_conflicts_with_tests_own_category_desc(self):
        errors = _validate([
            ("a.rs",
             "//! @category_desc Header intro\n"
             "/// @category Cat\n/// @feature F\n/// @description D\n"
             "/// @category_desc Test intro\n/// @case A\n"
             "#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(
            errors,
            [("a.rs", 2, 'conflicting @category_desc for category "Cat"')],
        )

    # @case Inheriting a header description is not a second occurrence
    def test_inheriting_header_description_is_not_a_second_occurrence(self):
        errors = _validate([
            ("a.rs",
             "//! @category Cat\n//! @feature F\n//! @description D\n"
             "/// @case A\n#[test]\nfn first() {}\n"
             "/// @feature F\n/// @case B\n#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(errors, [])

    # @case Header-only descriptions wait for a resolved test
    def test_header_only_description_waits_for_fully_resolved_test(self):
        errors = _validate([
            ("a.rs",
             "//! @description HeaderD\n"
             "/// @feature F\n/// @case A\n#[test]\nfn first() {}\n"
             "/// @category Cat\n/// @feature F\n/// @description TestD\n"
             "/// @case B\n#[test]\nfn second() {}\n"),
        ])
        conflicts = [
            e for e in errors
            if e[2].startswith('conflicting @description for feature ')
        ]
        self.assertEqual(
            conflicts,
            [("a.rs", 6, 'conflicting @description for feature "F"')],
        )

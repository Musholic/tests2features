# @category Discovery
# @category_desc Discovery expands inputs into test file paths.
# @feature Test file discovery
# @description Directories, globs, and file inputs expand to sorted, deduped
#   Rust and Python test paths with pruned directories excluded.
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.discovery import discover


class TestDiscovery(unittest.TestCase):
    def test_recursive_prune_sorted_dedupe_and_glob(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "b").mkdir()
            (root / "b" / "z.rs").write_text("")
            (root / "b" / "z.py").write_text("")
            (root / "a.rs").write_text("")
            (root / "a.py").write_text("")
            (root / ".git" / "nested").mkdir(parents=True)
            (root / ".git" / "nested" / "hidden.rs").write_text("")
            (root / ".git" / "nested" / "hidden.py").write_text("")
            (root / "target").mkdir()
            (root / "target" / "gen.rs").write_text("")
            (root / "target" / "gen.py").write_text("")
            found = discover(
                [str(root), str(root / "b" / "z.rs"), str(root / "*.rs"), str(root / "*.py")]
            )
            rel = [Path(p).relative_to(root).as_posix() for p in found]
            self.assertEqual(rel, ["a.py", "a.rs", "b/z.py", "b/z.rs"])
            self.assertEqual(found, sorted(found))

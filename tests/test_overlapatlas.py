import tempfile
import unittest
from pathlib import Path

from overlapatlas import compare, main, render, scan


class OverlapAtlasTests(unittest.TestCase):
    def test_renamed_files_and_different_subfolders_match(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            left = root / "photos"
            right = root / "old backup"
            (left / "2019").mkdir(parents=True)
            (right / "vacation").mkdir(parents=True)
            (left / "2019" / "beach.jpg").write_bytes(b"beach")
            (left / "2019" / "family.jpg").write_bytes(b"family")
            (left / "2019" / "only-left.txt").write_bytes(b"left")
            (right / "vacation" / "a.jpg").write_bytes(b"beach")
            (right / "vacation" / "b.jpg").write_bytes(b"family")
            (right / "vacation" / "only-right.txt").write_bytes(b"right")
            folders, count, errors = scan([left, right], set())
            matches = compare(folders, 2, 0.2, 100)
            self.assertEqual(count, 6)
            self.assertEqual(errors, [])
            pair = next(item for item in matches if item["left"] == str(left) and item["right"] == str(right))
            self.assertEqual(pair["shared"], 2)
            self.assertEqual(pair["score"], 0.5)
            self.assertEqual(pair["left_unique"], ["2019/only-left.txt"])
            self.assertEqual(pair["right_unique"], ["vacation/only-right.txt"])

    def test_ancestor_is_not_a_match_and_symlink_is_skipped(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            child = root / "child"
            child.mkdir()
            (child / "a").write_bytes(b"one")
            (child / "b").write_bytes(b"two")
            try:
                (root / "link").symlink_to(child, target_is_directory=True)
            except (OSError, NotImplementedError):
                pass
            folders, count, _ = scan([root], set())
            self.assertEqual(count, 2)
            self.assertEqual(compare(folders, 1, 0, 100), [])

    def test_report_escapes_filenames(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            content = render([{"left": "<left>", "right": "right", "score": 1.0, "shared": 1,
                               "left_unique": ["<script>alert(1)</script>"], "right_unique": [],
                               "shared_examples": [("a", "b")]}], [root], 2, [])
            self.assertNotIn("<script>alert(1)</script>", content)
            self.assertIn("&lt;script&gt;", content)

    def test_command_writes_report_without_changing_sources(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            left, right = root / "left", root / "right"
            left.mkdir()
            right.mkdir()
            for name, data in (("a", b"one"), ("b", b"two")):
                (left / name).write_bytes(data)
                (right / name).write_bytes(data)
            report = root / "result.html"
            self.assertEqual(main([str(left), str(right), "--output", str(report)]), 0)
            self.assertTrue(report.is_file())
            self.assertIn("2</b>shared", report.read_text(encoding="utf-8"))
            self.assertEqual(sorted(path.name for path in left.iterdir()), ["a", "b"])
            self.assertEqual(sorted(path.name for path in right.iterdir()), ["a", "b"])


if __name__ == "__main__":
    unittest.main()

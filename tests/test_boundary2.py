"""Boundary matrix: empty/bad inputs, symlinks, duplicates, CJK."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import triggercheck as tc  # noqa: E402

analyze, main, scan_dir, scan_paths = (tc.analyze, tc.main,
                                       tc.scan_dir, tc.scan_paths)


def write_skill(root, name, text):
    d = os.path.join(root, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return d


class BoundaryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_empty_dir(self):
        skills, issues = scan_dir(self.root)
        self.assertEqual((skills, issues), ([], []))
        r = analyze(skills)
        self.assertEqual(r["total"], 0)
        self.assertEqual(r["coverage"], 0.0)
        self.assertEqual(main(["scan", self.root]), 0)

    def test_missing_dir_exit_2(self):
        self.assertEqual(main(["scan", os.path.join(self.root, "nope")]), 2)

    def test_unclosed_frontmatter(self):
        write_skill(self.root, "bad-fm",
                    "---\nname: bad-fm\ndescription: never closed\n# Title\n")
        skills, issues = scan_dir(self.root)
        self.assertEqual(len(skills), 1)
        self.assertTrue(any("unclosed frontmatter" in i["issue"]
                            for i in issues))

    def test_bad_frontmatter_line_and_missing_fields(self):
        write_skill(self.root, "bad-line",
                    "---\nthis is not yaml at all\n---\n# Heading\n")
        skills, issues = scan_dir(self.root)
        r = analyze(skills)
        msgs = [i["issue"] for i in issues] + \
            [i["issue"] for i in r["checks"]["format_issues"]]
        self.assertTrue(any("bad frontmatter line" in m for m in msgs))
        self.assertTrue(any("missing 'name'" in m for m in msgs))
        self.assertTrue(any("missing/empty 'description'" in m
                            for m in msgs))

    def test_empty_and_binaryish_files(self):
        write_skill(self.root, "empty", "")
        d = os.path.join(self.root, "binaryish")
        os.makedirs(d)
        with open(os.path.join(d, "SKILL.md"), "wb") as f:
            f.write(b"\xff\xfe\x00garbage\x80" * 50)
        skills, _ = scan_dir(self.root)
        self.assertEqual(len(skills), 2)  # no crash, both listed
        self.assertEqual(analyze(skills)["total"], 2)

    def test_duplicate_name_two_roots_hard_and_shadowing(self):
        other = os.path.join(self.root, "other")
        os.makedirs(other)
        body = ("---\nname: dup\ndescription: Book hotels and compare "
                "hotel prices for trips.\n---\n# Dup\n")
        write_skill(self.root, "dup", body)
        write_skill(other, "dup", body)
        skills, _ = scan_paths([self.root, other])
        r = analyze(skills)
        self.assertEqual(len(r["pairs"]["hard"]), 1)
        self.assertEqual(len(r["checks"]["shadowing"]), 1)
        self.assertEqual(main(["scan", self.root, other]), 1)

    def test_symlink_skill_and_broken_symlink(self):
        real = write_skill(self.root, "real-skill",
                           "---\nname: real-skill\ndescription: "
                           "Translate documents between languages.\n"
                           "---\n# Real\n")
        os.symlink(real, os.path.join(self.root, "linked-skill"))
        os.symlink(os.path.join(self.root, "gone"),
                   os.path.join(self.root, "broken-link"))
        skills, issues = scan_dir(self.root)
        names = [s["name"] for s in skills]
        self.assertEqual(names.count("real-skill"), 1)
        self.assertTrue(any("broken symlink" in i["issue"] for i in issues))
        self.assertTrue(any("duplicate path via symlink" in i["issue"]
                            for i in issues))

    def test_huge_description_budget_and_truncation(self):
        write_skill(self.root, "huge",
                    "---\nname: huge\ndescription: " + "hotel booking " * 400
                    + "\n---\n# Huge\n")
        skills, issues = scan_dir(self.root)
        r = analyze(skills)
        self.assertTrue(any("description very long" in i["issue"]
                            for i in issues))
        self.assertTrue(r["checks"]["budget"]["long_descriptions"])
        self.assertTrue(r["checks"]["budget"]["over_budget"] is False
                        or r["checks"]["budget"]["total_description_chars"]
                        > 1000)

    def test_chinese_trigger_hard_pair(self):
        r = analyze([
            {"name": "hotel-a",
             "description": "预订酒店，查酒店价格和房型，帮用户订酒店房间。"},
            {"name": "hotel-b",
             "description": "订酒店专用：搜索酒店、比较酒店价格并完成酒店预订。"},
        ])
        self.assertEqual(len(r["pairs"]["hard"]), 1)

    def test_chinese_unrelated_no_pair(self):
        r = analyze([
            {"name": "hotel-a",
             "description": "预订酒店，查酒店价格和房型，帮用户订酒店房间。"},
            {"name": "recipe-a",
             "description": "根据食材推荐食谱，写家常菜做法和烹饪步骤。"},
        ])
        self.assertEqual(r["pairs"]["hard"], [])

    def test_ignore_pair_appeal_counts_suppressed(self):
        pair = [
            {"name": "hotel-a",
             "description": "Book hotels, compare hotel prices and rooms."},
            {"name": "hotel-b",
             "description": "Hotel booking: search hotels and book rooms."},
        ]
        r = analyze(pair, ignore={"pairs": [("hotel-a", "hotel-b")]})
        self.assertEqual(r["pairs"]["hard"], [])
        self.assertEqual(len(r["suppressed"]), 1)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Boundary-matrix tests. Run: python3 -m unittest discover tests"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import triggercheck as tc


def skill(name, desc="", **kw):
    return {"name": name, "source": "test", "description": desc, **kw}


def tiers(skills):
    r = tc.analyze(skills)
    return {t: [(p["a"], p["b"]) for p in r["pairs"][t]]
            for t in r["pairs"]}, r


class TestGrading(unittest.TestCase):
    def test_hard_same_capability_object_task(self):
        t, _ = tiers([skill("pdf-a", "Extract text and tables from PDF documents."),
                      skill("pdf-b", "Parse PDF files and extract text and tables.")])
        self.assertEqual(len(t["hard"]), 1)

    def test_adjacent_depth_is_suspect_not_hard(self):
        t, _ = tiers([skill("web-search", "Search the web for current information and return links."),
                      skill("deep-research", "Deep multi-source research with evidence checks and a cited report.")])
        self.assertEqual(t["hard"], [])
        self.assertEqual(len(t["suspect"]), 1)

    def test_disjoint_objects_compatible(self):
        t, _ = tiers([skill("office-docx", "Create and edit Word documents (.docx)."),
                      skill("office-pptx", "Create and edit PowerPoint presentations (.pptx).")])
        self.assertEqual(len(t["compatible"]), 1)
        self.assertEqual(t["hard"], [])

    def test_unknown_object_one_side_suspect(self):
        t, _ = tiers([skill("image-search", "Find images by text query and return image URLs."),
                      skill("web-search", "Search the web for current information and return links.")])
        self.assertEqual(t["hard"], [])

    def test_meta_words_alone_do_not_classify(self):
        _, r = tiers([skill("search-helper", "A skill that helps with search tasks and context."),
                      skill("publish-tool", "Publish and share content with this skill.")])
        self.assertEqual(r["classified"], 0)

    def test_name_object_extraction(self):
        # image/home objects live in the name; must not hard-clash
        t, _ = tiers([skill("image-search"), skill("home-search")])
        self.assertEqual(t["hard"], [])

    def test_low_confidence_capped_at_suspect(self):
        t, _ = tiers([skill("flight-booking"), skill("flight-booking-2")])
        self.assertEqual(t["hard"], [])

    def test_duplicate_name_shadowing_is_hard(self):
        t, _ = tiers([skill("dup", "Search the web for news and links."),
                      skill("dup", "Search the web for news and links.")])
        self.assertEqual(len(t["hard"]), 1)

    def test_polarity_clash_same_capability(self):
        t, _ = tiers([
            skill("zh-writer", "Write documents and reports in Chinese only, 中文输出。"),
            skill("en-writer", "Write documents and reports in English only, 英文输出。")])
        # documents domain + opposite language polarity
        self.assertTrue(t["hard"] or t["suspect"])

    def test_long_description_truncated(self):
        stuffed = "Cooking recipes and meal ideas. " * 20 + \
            "Search the web for current information."
        _, r = tiers([skill("cook", stuffed)])
        primaries = [s["primary"] for s in r["skills"]]
        self.assertNotEqual(primaries, ["web-search"])

    def test_chinese_name_and_description(self):
        t, r = tiers([skill("联网搜索助手", "联网搜索最新信息并返回来源链接。"),
                      skill("网页搜索", "搜索网页获取当前信息，返回摘要与链接。")])
        self.assertEqual(r["classified"], 2)
        self.assertTrue(t["hard"] or t["suspect"])

    def test_no_description_fallback_confidence(self):
        s = tc.enrich({"name": "hotel-booking", "title": "Hotel Booking"})
        self.assertEqual(s["confidence"], "low")
        self.assertEqual(s["primary"], "hotel")

    def test_explain_reasons_present(self):
        r = tc.analyze([skill("pdf-a", "Extract text from PDF documents."),
                        skill("pdf-b", "Extract tables from PDF files.")])
        self.assertTrue(all(p["reasons"] for p in r["pairs"]["hard"]))


class TestScan(unittest.TestCase):
    def _write(self, root, rel, text):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_empty_dir(self):
        with tempfile.TemporaryDirectory() as d:
            skills, issues = tc.scan_dir(d)
            self.assertEqual(skills, [])
            r = tc.analyze(skills)
            self.assertEqual(r["total"], 0)

    def test_bad_yaml_unclosed_frontmatter(self):
        with tempfile.TemporaryDirectory() as d:
            self._write(d, "bad/SKILL.md",
                        "---\nname: bad\ndescription: never closed\n# Title\n")
            skills, issues = tc.scan_dir(d)
            self.assertEqual(len(skills), 1)
            self.assertTrue(any("frontmatter" in i["issue"] for i in issues))

    def test_bad_yaml_line_and_block_scalar(self):
        with tempfile.TemporaryDirectory() as d:
            self._write(d, "x/SKILL.md",
                        "---\nname: x\nnot a kv line\ndescription: >\n"
                        "  Search the web\n  for news\n---\n# X\n")
            skills, issues = tc.scan_dir(d)
            self.assertIn("Search the web", skills[0]["description"])
            self.assertTrue(issues)

    def test_duplicate_names_in_scan(self):
        with tempfile.TemporaryDirectory() as d:
            for sub in ("a", "b"):
                self._write(d, f"{sub}/SKILL.md",
                            "---\nname: same\ndescription: Search the web "
                            "for news and links.\n---\n# Same\n")
            skills, _ = tc.scan_dir(d)
            t, _ = tiers(skills)
            self.assertEqual(len(t["hard"]), 1)

    def test_symlink_and_broken_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            real = os.path.join(d, "real")
            self._write(d, "real/SKILL.md",
                        "---\nname: real\ndescription: Search the web "
                        "for news.\n---\n# Real\n")
            os.symlink(real, os.path.join(d, "link"))
            os.symlink(os.path.join(d, "nope"), os.path.join(d, "broken"))
            skills, issues = tc.scan_dir(d)
            self.assertEqual(len(skills), 1)  # dedup by realpath
            self.assertTrue(any("broken symlink" in i["issue"]
                                for i in issues))

    def test_broken_reference_and_url_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            self._write(d, "x/SKILL.md",
                        "# X\nSee [guide](references/missing.md) and "
                        "[web](https://example.com/a.md) and "
                        "[anchor](#top).\n")
            _, issues = tc.scan_dir(d)
            broken = [i for i in issues if "broken reference" in i["issue"]]
            self.assertEqual(len(broken), 1)

    def test_flat_md_and_chinese_filename(self):
        with tempfile.TemporaryDirectory() as d:
            self._write(d, "翻译助手.md",
                        "---\nname: 翻译助手\ndescription: 将文本在中文和"
                        "英文之间互译。\n---\n# 翻译助手\n")
            skills, _ = tc.scan_dir(d)
            self.assertEqual(skills[0]["name"], "翻译助手")

    def test_very_long_description_issue(self):
        with tempfile.TemporaryDirectory() as d:
            self._write(d, "x/SKILL.md",
                        "---\nname: x\ndescription: " + "word " * 300 +
                        "\n---\n# X\n")
            _, issues = tc.scan_dir(d)
            self.assertTrue(any("very long" in i["issue"] for i in issues))


class TestCli(unittest.TestCase):
    def test_exit_codes_and_formats(self):
        with tempfile.TemporaryDirectory() as d:
            inv = os.path.join(d, "inv.json")
            with open(inv, "w") as f:
                json.dump([skill("pdf-a", "Extract text from PDF documents."),
                           skill("pdf-b", "Extract tables from PDF files.")], f)
            self.assertEqual(tc.main([inv]), 1)          # hard found
            self.assertEqual(tc.main([inv, "--format", "json"]), 1)
            self.assertEqual(tc.main([inv, "--format", "markdown"]), 1)
            with open(inv, "w") as f:
                json.dump([skill("weather", "Get current weather.")], f)
            self.assertEqual(tc.main([inv]), 0)          # clean
            self.assertEqual(tc.main([os.path.join(d, "missing.json")]), 2)
            self.assertEqual(tc.main([]), 2)


if __name__ == "__main__":
    unittest.main()

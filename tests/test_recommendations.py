"""Recommendation tests: every finding says conflict-or-not, why,
and what to do (keep/remove/rewrite/ignore), zh + en. Covers DSH
rank winner, Gemini cross-host copies, suspect confirm points,
format/broken-reference fixes."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import triggercheck as tc  # noqa: E402


def skill(root, name, desc, extra=""):
    d = os.path.join(root, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "SKILL.md"), "w") as f:
        f.write(f"---\nname: {name}\ndescription: {desc}\n---\n"
                f"# {name}\n{extra}")


HOTEL = ("Book hotels and compare hotel prices. Use when booking "
         "a hotel room or reserving accommodation.")


class TestRecommendations(unittest.TestCase):
    def test_verdict_and_hard_keep_remove_with_basis(self):
        r = tc.analyze([
            {"name": "hotel-booking", "description": HOTEL,
             "source": "/x/.dsh/skills/hotel-booking"},
            {"name": "hotel-search",
             "description": "Search hotels. Use when booking a "
                            "hotel room.",
             "source": "/x/.dsh/skills/hotel-search"}])
        self.assertEqual(r["verdict"]["level"], "conflict")
        self.assertIn("有冲突", r["verdict"]["zh"])
        rec = r["pairs"]["hard"][0]["recommendation"]
        self.assertIn("保留", rec["zh"])
        self.assertIn("keep", rec["en"].lower())
        self.assertTrue(rec["basis"])
        self.assertTrue(r["next_steps"])

    def test_no_conflict_verdict(self):
        r = tc.analyze([{"name": "pdf-tools",
                         "description": "Extract text from PDF "
                                        "documents."}])
        self.assertEqual(r["verdict"]["level"], "ok")
        self.assertIn("无冲突", r["verdict"]["zh"])

    def test_suspect_confirm_and_ignore_line(self):
        r = tc.analyze([
            {"name": "hotel-booking", "description": HOTEL},
            {"name": "travel-helper",
             "description": "Help with travel planning and hotel "
                            "ideas for trips."}])
        suspects = r["pairs"]["suspect"]
        if suspects:
            rec = suspects[0]["recommendation"]
            self.assertIn("人工确认", rec["zh"])
            self.assertIn("::", rec["zh"])

    def test_dsh_gemini_fixture(self):
        with tempfile.TemporaryDirectory() as td:
            proj_dsh = os.path.join(td, "proj/.dsh/skills")
            proj_gem = os.path.join(td, "proj/.gemini/skills")
            home_dsh = os.path.join(td, "home/.dsh/skills")
            skill(proj_dsh, "hotel-booking", HOTEL,
                  "See [g](references/missing.md)\n")
            skill(proj_gem, "hotel-booking", "Book hotels.")
            skill(home_dsh, "hotel-booking", HOTEL + " Worldwide.")
            skill(proj_gem, "Bad_Name", "")
            skills, issues = tc.scan_paths([
                {"label": "project-dsh", "path": proj_dsh},
                {"label": "project-gemini", "path": proj_gem},
                {"label": "dsh", "path": home_dsh}])
            r = tc.analyze(skills)
            # shadowing: DSH project copy wins, gemini unaffected
            shadow = r["checks"]["shadowing"][0]
            self.assertIn("proj/.dsh", shadow["winner_source"])
            rec = shadow["recommendation"]
            self.assertEqual(rec["action"],
                             "keep-dsh-winner-remove-shadowed")
            self.assertIn("被遮蔽", rec["zh"])
            self.assertIn("gemini", rec["zh"])
            # hard pairs all carry bilingual recommendations
            for p in r["pairs"]["hard"]:
                self.assertTrue(any(k in p["recommendation"]["zh"]
                                    for k in ("保留", "删除",
                                              "同步", "确认")))
                self.assertTrue(p["recommendation"]["en"])
                self.assertEqual(len(p["sources"]), 2)
            # cross-host dup is not told to delete blindly
            actions = [p["recommendation"]["action"]
                       for p in r["pairs"]["hard"]]
            self.assertIn("cross-host-copies", actions)
            self.assertIn("keep-dsh-winner-remove-shadowed", actions)
            # format + broken ref recommendations in text and JSON
            text = tc.render(r, issues, "text", explain=False)
            self.assertIn("结论 verdict", text)
            self.assertIn("推荐操作", text)
            self.assertIn("references/missing.md", text)
            data = json.loads(tc.render(r, issues, "json", False))
            self.assertTrue(data["issues"][0]["recommendation"]["zh"])
            fmt = data["checks"]["format_issues"]
            self.assertTrue(all(i["recommendation"]["en"]
                                for i in fmt))

    def test_same_scope_suggestion_not_nonsense(self):
        r = tc.analyze([
            {"name": "hotel-booking", "description": HOTEL,
             "source": "/a/hotel-booking"},
            {"name": "hotel-booking", "description": HOTEL,
             "source": "/b/hotel-booking"}])
        pair = r["pairs"]["hard"][0]
        self.assertIsNone(pair["suggestion"])
        self.assertIn("删除或改名", pair["recommendation"]["zh"])

    def test_compatible_no_action(self):
        r = tc.analyze([
            {"name": "hotel-booking", "description": HOTEL},
            {"name": "flight-booking",
             "description": "Book flights and compare flight "
                            "prices. Use when booking a flight "
                            "ticket."}])
        for p in r["pairs"]["compatible"]:
            self.assertEqual(p["recommendation"]["action"], "none")


if __name__ == "__main__":
    unittest.main()

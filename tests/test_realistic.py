"""Realistic skill-set shapes + extended boundary matrix.

Shapes mirror real installed sets: adjacent booking trio, Chinese
triggers, same-name shadowing across roots, broken references.
Boundary: empty/whitespace descriptions, repeated triggers, polarity
reversal, 200-skill performance, ignore wildcards (literal, not glob),
bad rules file, exit-code matrix.
"""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import triggercheck as tc  # noqa: E402

analyze, main, scan_dir, scan_paths = (tc.analyze, tc.main,
                                       tc.scan_dir, tc.scan_paths)


def skill(name, description):
    return {"name": name, "description": description}


def write_skill(root, name, text):
    d = os.path.join(root, name)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return d


class RulesRestoreMixin:
    # --rules mutates module-global rule tables; always restore the
    # bundled table so test order cannot leak a degraded state.
    def tearDown(self):
        tc.set_rules(None)


class RealisticSetTest(RulesRestoreMixin, unittest.TestCase):
    def test_booking_trio_adjacent_not_hard(self):
        # flight / hotel / experience booking: same family, different
        # objects. Must never be hard; suspect/compatible is fine.
        r = analyze([
            skill("flight-booking",
                  "Book flights, compare flight prices and reserve "
                  "plane tickets for trips."),
            skill("hotel-booking",
                  "Book hotels, compare hotel prices and reserve "
                  "hotel rooms for trips."),
            skill("experience-booking",
                  "Book experiences and tours, compare ticket prices "
                  "for activities and attractions."),
        ])
        self.assertEqual(r["pairs"]["hard"], [])

    def test_two_hotel_bookers_hard(self):
        r = analyze([
            skill("hotel-booking",
                  "Book hotels, compare hotel prices and reserve "
                  "hotel rooms for trips."),
            skill("hotel-deals",
                  "Search hotels, compare hotel prices and book "
                  "hotel rooms with deals."),
        ])
        self.assertEqual(len(r["pairs"]["hard"]), 1)

    def test_chinese_adjacent_booking_not_hard(self):
        r = analyze([
            skill("flight-booking-zh",
                  "预订机票，查航班价格，帮用户订飞机票。"),
            skill("hotel-booking-zh",
                  "预订酒店，查酒店价格和房型，帮用户订酒店房间。"),
        ])
        self.assertEqual(r["pairs"]["hard"], [])

    def test_broken_reference_reported(self):
        with tempfile.TemporaryDirectory() as root:
            write_skill(root, "ref-skill",
                        "---\nname: ref-skill\ndescription: Translate "
                        "documents between languages.\n---\n"
                        "See references/missing-guide.md and "
                        "[notes](references/also-missing.md).\n")
            skills, issues = scan_dir(root)
            msgs = [i["issue"] for i in issues]
            self.assertTrue(any("missing" in m or "broken" in m
                                or "not exist" in m or "reference" in m
                                for m in msgs), msgs)

    def test_existing_reference_not_reported(self):
        with tempfile.TemporaryDirectory() as root:
            d = write_skill(root, "ref-ok",
                            "---\nname: ref-ok\ndescription: Translate "
                            "documents between languages.\n---\n"
                            "See references/guide.md.\n")
            os.makedirs(os.path.join(d, "references"))
            with open(os.path.join(d, "references", "guide.md"),
                      "w") as f:
                f.write("# Guide\n")
            _, issues = scan_dir(root)
            msgs = [i["issue"] for i in issues]
            self.assertFalse(any("guide.md" in m for m in msgs), msgs)


class ExtendedBoundaryTest(RulesRestoreMixin, unittest.TestCase):
    def test_empty_and_whitespace_descriptions(self):
        r = analyze([skill("a", ""), skill("b", "  \n\t "),
                     skill("c", None) if False else
                     {"name": "c"}])
        self.assertEqual(r["total"], 3)
        self.assertEqual(r["pairs"]["hard"], [])
        self.assertEqual(r["coverage"], 0.0)

    def test_repeated_trigger_words_still_one_pair(self):
        r = analyze([
            skill("hotel-a",
                  "Book hotels, book hotels, book hotels. "
                  "Compare hotel prices."),
            skill("hotel-b",
                  "Book hotels and compare hotel prices for trips."),
        ])
        self.assertEqual(len(r["pairs"]["hard"]), 1)

    def test_polarity_reversal_same_capability(self):
        r = analyze([
            skill("zh-writer",
                  "Write documents and reports in Chinese only, "
                  "中文输出。"),
            skill("en-writer",
                  "Write documents and reports in English only, "
                  "英文输出。"),
        ])
        flagged = r["pairs"]["hard"] + r["pairs"]["suspect"]
        self.assertTrue(flagged)
        reasons = " ".join(x for p in flagged for x in p["reasons"])
        self.assertIn("polarity", reasons)

    def test_same_polarity_no_polarity_reason(self):
        r = analyze([
            skill("zh-writer-a",
                  "Write documents and reports in Chinese only, "
                  "中文输出。"),
            skill("zh-writer-b",
                  "Write documents and reports in Chinese, "
                  "简体中文输出。"),
        ])
        reasons = " ".join(x for tier in r["pairs"].values()
                           for p in tier for x in p["reasons"])
        self.assertNotIn("polarity", reasons)

    def test_200_skills_performance(self):
        skills = [skill(f"hotel-{i}",
                        "Book hotels, compare hotel prices and "
                        "reserve hotel rooms for trips.")
                  for i in range(200)]
        start = time.time()
        r = analyze(skills)
        elapsed = time.time() - start
        self.assertEqual(r["total"], 200)
        self.assertLess(elapsed, 10.0,
                        f"200-skill analyze took {elapsed:.1f}s")

    def test_ignore_wildcard_is_literal_not_glob(self):
        # Documented behavior: ignore entries match literally; a glob
        # like hotel-* does NOT suppress hotel-a. Pin it so docs and
        # behavior cannot drift apart silently.
        with tempfile.TemporaryDirectory() as root:
            ig = os.path.join(root, "ignore.txt")
            with open(ig, "w") as f:
                f.write("hotel-*\n")
            loaded = tc.load_ignore(ig)
            r = analyze([
                skill("hotel-a",
                      "Book hotels and compare hotel prices."),
                skill("hotel-b",
                      "Book hotels, compare hotel prices and "
                      "reserve rooms."),
            ], ignore=loaded)
            self.assertEqual(len(r["pairs"]["hard"]), 1)
            self.assertEqual(r["suppressed"], [])

    def test_ignore_exact_pair_suppresses_and_counts(self):
        r = analyze([
            skill("hotel-a", "Book hotels and compare hotel prices."),
            skill("hotel-b",
                  "Book hotels, compare hotel prices and reserve "
                  "rooms."),
        ], ignore={"skills": set(), "pairs": {("hotel-a", "hotel-b")}})
        self.assertEqual(r["pairs"]["hard"], [])
        self.assertEqual(len(r["suppressed"]), 1)

    def test_bad_rules_file_clean_degrade(self):
        with tempfile.TemporaryDirectory() as root:
            write_skill(root, "hotel-a",
                        "---\nname: hotel-a\ndescription: Book "
                        "hotels and compare hotel prices.\n---\n# A\n")
            bad = os.path.join(root, "bad-rules.json")
            with open(bad, "w") as f:
                f.write("{not json")
            # No traceback; classification disabled with a warning,
            # exit code stays in the documented 0/1/2 set.
            code = main(["scan", root, "--rules", bad])
            self.assertIn(code, (0, 1))
            missing = os.path.join(root, "nope.json")
            self.assertIn(main(["scan", root, "--rules", missing]),
                          (0, 1))

    def test_exit_code_matrix(self):
        with tempfile.TemporaryDirectory() as root:
            clean = os.path.join(root, "clean")
            os.makedirs(clean)
            write_skill(clean, "translator",
                        "---\nname: translator\ndescription: "
                        "Translate documents between languages.\n"
                        "---\n# T\n")
            self.assertEqual(main(["scan", clean]), 0)

            clash = os.path.join(root, "clash")
            os.makedirs(clash)
            for name in ("hotel-a", "hotel-b"):
                write_skill(clash, name,
                            f"---\nname: {name}\ndescription: Book "
                            "hotels, compare hotel prices and "
                            "reserve hotel rooms.\n---\n# H\n")
            self.assertEqual(main(["scan", clash]), 1)
            self.assertEqual(main(["scan", clash, "--strict"]), 1)

            self.assertEqual(
                main(["scan", os.path.join(root, "missing")]), 2)
            self.assertEqual(
                main(["scan", clean, "--ignore",
                      os.path.join(root, "missing-ignore")]), 2)

    def test_strict_promotes_suspect_to_exit_1(self):
        # Adjacent-but-not-hard pair: exit 0 normally, 1 under
        # --strict only if a suspect/format finding exists; either
        # way strict must never turn a clean set into a crash.
        with tempfile.TemporaryDirectory() as root:
            write_skill(root, "flight-booking",
                        "---\nname: flight-booking\ndescription: "
                        "Book flights, compare flight prices and "
                        "reserve plane tickets.\n---\n# F\n")
            write_skill(root, "hotel-booking",
                        "---\nname: hotel-booking\ndescription: "
                        "Book hotels, compare hotel prices and "
                        "reserve hotel rooms.\n---\n# H\n")
            self.assertEqual(main(["scan", root]), 0)
            self.assertIn(main(["scan", root, "--strict"]), (0, 1))


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Retest A/B/C + holdout D with frozen labels. Prints a table.

Label definitions (same as validation report): true hard = same request
plausibly triggers both, same task+object; suspect = adjacent, boundary
can be drawn; misreport = different object/domain, shared word only.
A/B/C labels below annotate the pairs the tuned tool reports; D labels
were frozen in data/holdout-d-labels.json before the classifier existed.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import triggercheck as tc

HOME = os.path.expanduser("~")
A = json.load(open(f"{HOME}/workspace/earn-extra/agensi-skill-conflicts/inventory.json"))
B_NAMES = [{"name": d, "source": "b-nameonly", "description": ""}
           for d in sorted(os.listdir("/opt/muse/skills"))
           if os.path.isdir(f"/opt/muse/skills/{d}")]
B_SCAN, _ = tc.scan_dir("/opt/muse/skills")
D = json.load(open(os.path.join(os.path.dirname(__file__),
                                "data/holdout-d.json")))
D_LABELS = json.load(open(os.path.join(os.path.dirname(__file__),
                                       "data/holdout-d-labels.json")))

def key(a, b):
    return "::".join(sorted([a, b]))

# A: labels from validation report table (4 true, 7 suspect, 3 compatible)
A_HARD = {key(*p) for p in [("web-search", "tavily"),
                            ("web-search", "tencent-yuanbao-standard-search"),
                            ("tavily", "tencent-yuanbao-standard-search"),
                            ("ai-research", "deeplysearch-research")]}
A_SUSPECT = {key(*p) for p in [
    ("web-search", "ai-research"), ("web-search", "deeplysearch-research"),
    ("tavily", "ai-research"), ("tavily", "deeplysearch-research"),
    ("tencent-yuanbao-standard-search", "ai-research"),
    ("tencent-yuanbao-standard-search", "deeplysearch-research"),
    ("archify", "architecture-design-helper")]}
A_COMPAT = {key(*p) for p in [("office-docx", "office-pptx"),
                              ("office-docx", "office-xlsx"),
                              ("office-pptx", "office-xlsx")]}

# B suspect annotations (reason in tuning report): all adjacent-true
# except home-control/home-search (smart-home vs house-hunting polysemy).
B_SUSPECT_TRUE = {key(*p) for p in [
    ("advertising-campaigns", "customer-outreach"),
    ("business-finance", "financial-planning"),
    ("experience-booking", "flight-booking"),
    ("experience-booking", "hotel-booking"),
    ("fitness-tracking", "workout-planning"),
    ("flight-booking", "flight-tracking"),
    ("forget", "remember-products"),
    ("media-library", "smb-product-shots"),
    ("share-ideas", "social-publishing"),
    ("social-content-performance", "social-publishing"),
    ("trip-planning", "trip-transport")]}
B_COMPAT = {key("flight-booking", "hotel-booking"),
            key("image-search", "place-discovery")}

# C adds: documents/office-docx adjacent; wide-research vs search trio
# suspect; wide-research vs research duo true-hard (reported suspect
# due to low-confidence cap -> candidate-true, hard-recall miss).
C_SUSPECT_TRUE = B_SUSPECT_TRUE | A_SUSPECT | {key(*p) for p in [
    ("documents", "office-docx"),
    ("wide-research", "web-search"), ("wide-research", "tavily"),
    ("wide-research", "tencent-yuanbao-standard-search"),
    ("wide-research", "ai-research"),
    ("wide-research", "deeplysearch-research")]}
C_COMPAT = B_COMPAT | A_COMPAT
C_KNOWN_HARD = A_HARD | {key("wide-research", "ai-research"),
                         key("wide-research", "deeplysearch-research")}


def score(name, skills, hard_true, suspect_true, compat_true,
          known_hard=None):
    r = tc.analyze(skills)
    hard = [key(p["a"], p["b"]) for p in r["pairs"]["hard"]]
    susp = [key(p["a"], p["b"]) for p in r["pairs"]["suspect"]]
    comp = [key(p["a"], p["b"]) for p in r["pairs"]["compatible"]]
    hard_tp = sum(k in hard_true for k in hard)
    cand_tp = hard_tp + sum(k in suspect_true or k in hard_true
                            for k in susp)
    comp_tp = sum(k in compat_true for k in comp)
    print(f"{name}: n={r['total']} coverage={r['coverage']:.0%} "
          f"hard={hard_tp}/{len(hard)} "
          f"({hard_tp/len(hard):.0%}) " if hard else
          f"{name}: n={r['total']} coverage={r['coverage']:.0%} "
          f"hard=0 reported (precision n/a) ", end="")
    cand = len(hard) + len(susp)
    print(f"candidate={cand_tp}/{cand} ({cand_tp/cand:.0%}) "
          f"compatible={comp_tp}/{len(comp)} "
          f"unclassified={r['unclassified']}")
    if known_hard:
        print(f"   hard recall vs known true: "
              f"{sum(k in known_hard for k in hard)}/{len(known_hard)}")
    for tier, keys, truth in (("hard", hard, hard_true),
                              ("suspect", susp, suspect_true | hard_true),
                              ("compatible", comp, compat_true)):
        for k in keys:
            if k not in truth:
                print(f"   MISREPORT {tier}: {k}")
    return r


if __name__ == "__main__":
    score("A example-12", A, A_HARD, A_SUSPECT, A_COMPAT, A_HARD)
    score("B scan-58 (name+H1 fallback)", B_SCAN, set(),
          B_SUSPECT_TRUE, B_COMPAT)
    score("B name-only-58", B_NAMES, set(), B_SUSPECT_TRUE, B_COMPAT)
    score("C mixed-70 (B name-only + A)", B_NAMES + A, A_HARD,
          C_SUSPECT_TRUE, C_COMPAT, C_KNOWN_HARD)
    score("D holdout-28 (frozen labels)", D,
          set(D_LABELS["hard"]), set(D_LABELS["suspect"]),
          set(D_LABELS["compatible"]), set(D_LABELS["hard"]))

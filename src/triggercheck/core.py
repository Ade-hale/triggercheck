#!/usr/bin/env python3
"""triggercheck.

Set-level trigger-collision check for installed agent skills.

Unlike the two-tier predecessor (dsh-skill-conflicts port), pairs are
graded in three tiers:

  hard       same capability + overlapping object + shared strong trigger
  suspect    adjacent capability / unknown object / weak evidence
  compatible same family, disjoint artifacts (docx vs pptx)

Design rules learned from the 2026-12-17 validation (hard precision
36%/0%/21% for the old rules):

  * bare meta words (skill/search/publish/context/share) never classify
    a skill on their own; domains require trigger phrases or specific
    vocabulary, matched on word boundaries, not substrings;
  * objects are extracted from the name too, and an unknown object on
    one side downgrades to suspect instead of defaulting to conflict;
  * only the first DESC_LIMIT chars of the description (plus
    whenToUse) participate in trigger judgement; body text never does;
  * skills without frontmatter fall back to name + H1 title at low
    confidence, and low-confidence pairs are capped at suspect
    (duplicate-name shadowing excepted);
  * every verdict carries its reasons (--explain, always in JSON).

Read-only. Zero dependencies. Exit codes: 0 = no hard clash,
1 = hard clash found, 2 = input/usage error.
"""

import argparse
import json
import math
import os
import re
import sys

DESC_LIMIT = 240
WTU_LIMIT = 160

# ---------------------------------------------------------------- rules
# Rule tables live in rules.json next to this file (community-editable
# data, not code). Loading failure degrades gracefully: empty tables,
# everything unclassified, warning surfaced in the report -- never a
# crash. --rules PATH loads an alternate table.
_RULE_KEYS = ("domains", "objects", "tasks", "meta_stop", "zh_terms",
              "verb_classes", "polarity")


def load_rules(path=None):
    """Return (rules_dict, warnings). Never raises."""
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "rules.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("rules file must be a JSON object")
        warnings = [f"rules file missing key: {k}"
                    for k in _RULE_KEYS if k not in data]
        for k in ("domains", "objects", "tasks", "meta_stop",
                  "zh_terms", "polarity"):
            if k in data and not isinstance(data[k], list):
                raise ValueError(f"rules key {k} must be a list")
        if "verb_classes" in data and not isinstance(data["verb_classes"], dict):
            raise ValueError("rules key verb_classes must be an object")
        return data, warnings
    except (OSError, ValueError) as e:
        return {}, [f"rules not loaded ({e}); "
                    "capability classification disabled"]


def _apply_rules(data):
    global DOMAINS, OBJECTS, TASKS, META_STOP, ZH_TERMS, VERB_CLASSES, POLARITY
    DOMAINS = data.get("domains", [])
    OBJECTS = [(o[0], o[1]) for o in data.get("objects", [])
               if isinstance(o, (list, tuple)) and len(o) == 2]
    TASKS = data.get("tasks", [])
    META_STOP = set(data.get("meta_stop", []))
    ZH_TERMS = data.get("zh_terms", [])
    VERB_CLASSES = data.get("verb_classes", {})
    POLARITY = [(p[0], p[1], p[2]) for p in data.get("polarity", [])
                if isinstance(p, (list, tuple)) and len(p) == 3]


RULES, RULES_WARNINGS = load_rules()
_apply_rules(RULES)


def set_rules(path):
    """Load alternate rules; returns warnings. Used by --rules."""
    global RULES, RULES_WARNINGS
    RULES, RULES_WARNINGS = load_rules(path)
    _apply_rules(RULES)
    return RULES_WARNINGS


# ------------------------------------------------- extra check tables
# Deliberately tiny. This is a hint layer, NOT a security audit; for
# real scanning use Cisco skill-scanner or NVIDIA SkillSpector.
DANGER_PATTERNS = [
    (r"curl\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba)?sh\b", "curl piped to shell"),
    (r"wget\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba)?sh\b", "wget piped to shell"),
    (r"base64\s+(?:-d|--decode)[^\n|]*\|\s*(?:ba)?sh\b",
     "base64 decode piped to shell"),
    (r"eval\s+\$\(\s*curl", "eval of remote content"),
    (r"rm\s+-rf\s+/(?:\s|$|\*)", "rm -rf on root path"),
    (r"chmod\s+(?:-R\s+)?777\b", "chmod 777"),
    (r"--dangerously-skip-permissions", "dangerously-skip-permissions flag"),
]
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DESC_BUDGET_DEFAULT = 20000   # total description chars across the set
DESC_SINGLE_WARN = 1000       # per-skill description chars


def _word_hit(term, hay):
    """Word-boundary match for ASCII terms; substring for CJK/phrases."""
    if re.fullmatch(r"[a-z0-9][a-z0-9 \-]*\*?", term):
        stem = term.endswith("*")
        core = term.rstrip("*").replace(" ", r"\s+").replace("-", r"[-\s]")
        pat = r"(?<![a-z0-9])" + core + (r"[a-z]*" if stem else r"(?![a-z0-9])")
        return re.search(pat, hay) is not None
    return term in hay


def _tokens(text):
    toks = set()
    for w in re.split(r"[^a-z0-9]+", text.lower()):
        if len(w) >= 3 and w not in META_STOP:
            toks.add(w)
    for t in ZH_TERMS:
        if t in text:
            toks.add(t)
    return toks


def enrich(skill):
    name = skill.get("name") or "unnamed"
    desc = (skill.get("description") or "")[:DESC_LIMIT]
    wtu = (skill.get("whenToUse") or skill.get("when_to_use") or "")[:WTU_LIMIT]
    title = skill.get("title") or ""
    name_text = name.replace("-", " ").replace("_", " ").lower()
    desc_text = f"{desc} {wtu}".lower()
    fallback_text = f"{name_text} {title}".lower()

    scores = {}
    evidence = {}
    for d in DOMAINS:
        score = 0
        hits = []
        for p in d["phrases"]:
            if _word_hit(p, name_text) or _word_hit(p, fallback_text):
                score += 4; hits.append(f"name/title phrase '{p}'")
            elif _word_hit(p, desc_text):
                score += 4; hits.append(f"phrase '{p}'")
        for w in d["words"]:
            if _word_hit(w, name_text):
                score += 3; hits.append(f"name word '{w}'")
            elif _word_hit(w, desc_text):
                score += 1; hits.append(f"word '{w}'")
        if score:
            scores[d["id"]] = score
            evidence[d["id"]] = hits

    primary, secondary = None, []
    if scores:
        ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
        if ranked[0][1] >= 3:
            primary = ranked[0][0]
            secondary = [k for k, v in ranked[1:]
                         if v >= 3 and v >= 0.6 * ranked[0][1]]

    hay = f"{name_text} {desc_text} {title.lower()}"
    objects = {oid for oid, keys in OBJECTS
               if any(_word_hit(k, hay) for k in keys)}
    tasks = {t for t in TASKS if _word_hit(t + ("*" if t.isascii() else ""), hay)}
    verb_classes = {cid for cid, verbs in VERB_CLASSES.items()
                    if any(_word_hit(v + ("*" if v.isascii() else ""), hay)
                           for v in verbs)}
    polarity = {}
    for pid, a_keys, b_keys in POLARITY:
        a = any(k in desc_text for k in a_keys)
        b = any(k in desc_text for k in b_keys)
        if a and not b:
            polarity[pid] = "a"
        elif b and not a:
            polarity[pid] = "b"

    if len(desc.strip()) >= 20:
        confidence = "high"
    elif desc.strip():
        confidence = "medium"
    else:
        confidence = "low"  # name + H1 fallback only

    return {
        **skill, "name": name, "description": desc, "whenToUse": wtu,
        "primary": primary, "secondary": secondary,
        "scores": scores, "evidence": evidence,
        "objects": objects, "tasks": tasks, "verb_classes": verb_classes,
        "polarity": polarity,
        "tokens": _tokens(f"{name_text} {desc} {wtu}"),
        "confidence": confidence,
    }


def _domain(domain_id):
    return next((d for d in DOMAINS if d["id"] == domain_id), None)


def classify_pair(a, b):
    """Return (tier, reasons) or (None, []) if unrelated."""
    reasons = []
    norm = lambda s: re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", s.lower())
    if norm(a["name"]) == norm(b["name"]):
        return "hard", ["duplicate name (shadowing): same normalized name "
                        "from two sources"]

    da, db = _domain(a["primary"]), _domain(b["primary"])
    if not da or not db:
        # polarity clash with a shared object is still a candidate even
        # when one side is too weakly described to classify
        polar = [p for p in a["polarity"]
                 if p in b["polarity"]
                 and a["polarity"][p] != b["polarity"][p]]
        if polar and (a["objects"] & b["objects"]):
            return "suspect", [f"opposite polarity constraint: "
                               f"{', '.join(polar)}",
                               "shared object(s): "
                               + ", ".join(sorted(a["objects"]
                                                  & b["objects"])),
                               "capability unclassified on one side"]
        return None, []
    same_domain = da["id"] == db["id"]
    same_family = da["family"] == db["family"]
    cross_secondary = (a["primary"] in b["secondary"]
                       or b["primary"] in a["secondary"])
    if not (same_family or cross_secondary):
        return None, []

    obj_overlap = a["objects"] & b["objects"]
    obj_disjoint = bool(a["objects"] and b["objects"]
                        and not obj_overlap)
    obj_unknown = bool(a["objects"]) != bool(b["objects"])
    obj_both_generic = not a["objects"] and not b["objects"]
    shared_tasks = a["tasks"] & b["tasks"]
    shared_tokens = (a["tokens"] & b["tokens"]) - set(TASKS)
    union = a["tokens"] | b["tokens"]
    jaccard = len(a["tokens"] & b["tokens"]) / len(union) if union else 0.0
    polar = [p for p in a["polarity"]
             if p in b["polarity"] and a["polarity"][p] != b["polarity"][p]]
    low_conf = "low" in (a["confidence"], b["confidence"])

    if same_domain:
        reasons.append(f"same capability '{da['label']}' "
                        f"({'; '.join(a['evidence'].get(da['id'], []))} / "
                        f"{'; '.join(b['evidence'].get(db['id'], []))})")
    elif same_family:
        reasons.append(f"adjacent capabilities '{da['label']}' / "
                        f"'{db['label']}' in family '{da['family']}'")
    if cross_secondary and not same_domain:
        reasons.append("one side's primary capability is the other's "
                       "secondary")
    if obj_overlap:
        reasons.append(f"shared object(s): {', '.join(sorted(obj_overlap))}")
    elif obj_disjoint:
        reasons.append(f"disjoint objects: {sorted(a['objects'])} vs "
                       f"{sorted(b['objects'])}")
    elif obj_unknown:
        reasons.append("object unknown on one side, specific on the other")
    elif obj_both_generic:
        reasons.append("both claim generic scope (no specific object)")
    if shared_tasks:
        reasons.append(f"shared task verb(s): {', '.join(sorted(shared_tasks))}")
    if shared_tokens:
        reasons.append("shared distinctive token(s): "
                       + ", ".join(sorted(shared_tokens)[:8]))
    if polar:
        reasons.append(f"opposite polarity constraint: {', '.join(polar)}")
    if low_conf:
        reasons.append("low-confidence input (name/title fallback)")

    strong = bool(shared_tasks and (obj_overlap or not obj_unknown)) \
        or len(shared_tokens) >= 2 or jaccard >= 0.18

    if polar and same_domain and not low_conf:
        return "hard", reasons + ["polarity clash inside same capability"]
    if same_domain and obj_disjoint:
        return "compatible", reasons
    if same_domain and not obj_unknown and strong and not low_conf:
        # both-generic needs a shared task verb as the strong trigger;
        # token overlap alone is not enough for generic capabilities
        if obj_both_generic and not shared_tasks:
            return "suspect", reasons
        return "hard", reasons
    shared_classes = a["verb_classes"] & b["verb_classes"]
    if obj_disjoint and (same_domain or shared_tasks or shared_classes
                         or cross_secondary):
        return "compatible", reasons
    # Suspect gate: family adjacency alone is not evidence. Require an
    # overlapping trigger surface.
    if shared_classes:
        reasons.append("shared verb class: "
                       + ", ".join(sorted(shared_classes)))
    if same_domain or cross_secondary or obj_overlap or shared_tokens:
        return "suspect", reasons
    if shared_classes and not obj_unknown:
        return "suspect", reasons
    return None, []



def _pair_key(a, b):
    return tuple(sorted([a, b]))


def _suggestion(a, b, tier):
    """Template boundary sentence for a hard/suspect pair."""
    if tier == "compatible":
        return None
    da, db = _domain(a["primary"]), _domain(b["primary"])
    la = da["label"] if da else (a["primary"] or "its task")
    lb = db["label"] if db else (b["primary"] or "its task")
    oa = ", ".join(sorted(a["objects"]))
    ob = ", ".join(sorted(b["objects"]))
    scope_a = f"{oa} ({la})" if oa else la
    scope_b = f"{ob} ({lb})" if ob else lb
    if a["name"] == b["name"] or scope_a == scope_b:
        return None  # same name/scope: boundary sentence is nonsense;
        # the recommendation (keep one copy) is the actionable output
    return (f"Use when the request is about {scope_a}; do NOT use "
            f"for {scope_b} — use {b['name']} instead. "
            f"(mirror this boundary in {b['name']})")


# ------------------------------------------------------- recommendations
# Every finding must answer: is there a conflict, why, and what to do
# next (keep which / remove which / rewrite which trigger / ignore).
# Recommendations are deterministic and bilingual (zh + en); they are
# advice only -- triggercheck never edits or deletes anything.

def _host_of(skill):
    """Runtime host from root label or source path, else None."""
    root = str(skill.get("root") or "")
    src = str(skill.get("source") or "")
    for host in ("claude", "codex", "gemini", "dsh", "agents"):
        if host in root or f"/.{host}/" in src or f"\\.{host}\\" in src:
            return host
    return None


def _quality(s):
    """Completeness score used to pick which copy to keep. Basis is
    reported, never hidden: confidence, description length, specific
    objects, whenToUse, minus format/broken-ref defects."""
    score = {"high": 30, "medium": 15, "low": 0}.get(s.get("confidence"), 0)
    desc_len = len(s.get("description") or "")
    score += min(desc_len, 240) / 12.0
    score += 4 * len(s.get("objects") or [])
    if s.get("whenToUse"):
        score += 5
    score -= 6 * len(s.get("format_issues") or [])
    score -= 4 * len(s.get("broken_refs") or [])
    basis = [f"confidence={s.get('confidence')}",
             f"description {desc_len} chars",
             f"objects={sorted(s.get('objects') or []) or 'generic'}"]
    if s.get("format_issues"):
        basis.append(f"{len(s['format_issues'])} format issue(s)")
    if s.get("broken_refs"):
        basis.append(f"{len(s['broken_refs'])} broken reference(s)")
    return round(score, 1), basis


def _keep_remove(a, b):
    qa, ba = _quality(a)
    qb, bb = _quality(b)
    if qa >= qb:
        return a, b, qa, qb, ba, bb
    return b, a, qb, qa, bb, ba


def _src(s):
    return s.get("source") or s["name"]


def _recommend_pair(a, b, tier, reasons):
    if tier == "compatible":
        return {"action": "none",
                "zh": "无需处理：范围不重叠，可共存。",
                "en": "No action: disjoint scope, they can coexist."}
    keep, drop, qk, qd, bk, bd = _keep_remove(a, b)
    norm = lambda x: re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", x.lower())
    dup_name = norm(a["name"]) == norm(b["name"])
    ha, hb = _host_of(a), _host_of(b)
    jac = (len(a["tokens"] & b["tokens"]) / len(a["tokens"] | b["tokens"])
           if (a["tokens"] | b["tokens"]) else 0.0)
    if tier == "suspect":
        return {
            "action": "confirm-then-split-or-ignore",
            "keep": keep["name"], "basis": bk,
            "zh": (f"先人工确认：两者是否服务同一类请求？"
                   f"若是，保留信息更全的 {keep['name']}（{_src(keep)}），"
                   f"删除或合并 {drop['name']}（{_src(drop)}）；"
                   f"若不是，把各自 description 改成互斥触发"
                   f"（写清 Use when… / Do NOT use for…），"
                   f"确认无冲突后加 ignore 行 "
                   f"`{a['name']}::{b['name']}` 申诉消音。"),
            "en": (f"Confirm manually whether both serve the same "
                   f"requests. If yes, keep the more complete "
                   f"{keep['name']} ({_src(keep)}) and remove/merge "
                   f"{drop['name']} ({_src(drop)}). If no, rewrite "
                   f"both descriptions with mutually exclusive "
                   f"triggers (Use when… / Do NOT use for…), then "
                   f"silence with ignore line "
                   f"`{a['name']}::{b['name']}`.")}
    # hard
    if dup_name and ha and hb and ha != hb:
        return {
            "action": "cross-host-copies",
            "keep": keep["name"], "basis": bk,
            "zh": (f"同名但分属不同宿主（{ha} / {hb}），各自宿主里只加载"
                   f"自己那份，不必然冲突。若两个宿主都用，保留两份但"
                   f"同步 description 防漂移；只用一个宿主就删另一个的"
                   f"副本。信息更全的是 {keep['name']}（{_src(keep)}）。"),
            "en": (f"Same name in different hosts ({ha} / {hb}); each "
                   f"host loads only its own copy, so this is not "
                   f"necessarily a conflict. Keep both if you use "
                   f"both hosts, but sync descriptions to avoid "
                   f"drift; otherwise delete the unused host's copy. "
                   f"More complete copy: {keep['name']} "
                   f"({_src(keep)}).")}
    if dup_name and a.get("root") in DSH_RANKS \
            and b.get("root") in DSH_RANKS:
        winner, loser = (a, b) if DSH_RANKS[a["root"]] \
            < DSH_RANKS[b["root"]] else (b, a)
        return {
            "action": "keep-dsh-winner-remove-shadowed",
            "keep": winner["name"], "keep_source": _src(winner),
            "remove_source": _src(loser),
            "basis": [f"DSH rank {winner['root']}="
                      f"{DSH_RANKS[winner['root']]} wins over "
                      f"{loser['root']}={DSH_RANKS[loser['root']]}"],
            "zh": (f"DSH 里生效的是 {_src(winner)}"
                   f"（rank {DSH_RANKS[winner['root']]}），删除或"
                   f"改名被遮蔽的 {_src(loser)}；想保留后者内容就"
                   "先合并进生效份再删。"),
            "en": (f"In DSH, {_src(winner)} loads (rank "
                   f"{DSH_RANKS[winner['root']]}); delete or rename "
                   f"the shadowed {_src(loser)}. To keep its "
                   "content, merge it into the winning copy first.")}
    if dup_name:
        return {
            "action": "keep-one-remove-shadowed",
            "keep": keep["name"], "keep_source": _src(keep),
            "remove_source": _src(drop), "basis": bk,
            "zh": (f"保留 {keep['name']}（{_src(keep)}，依据："
                   f"{'; '.join(bk)}），删除或改名另一份"
                   f"（{_src(drop)}）；同名两份只会有一份被加载，"
                   f"另一份改了也不生效。"),
            "en": (f"Keep {keep['name']} ({_src(keep)}; basis: "
                   f"{'; '.join(bk)}) and delete or rename the other "
                   f"copy ({_src(drop)}); with duplicate names only "
                   f"one copy loads, edits to the other do nothing.")}
    if jac >= 0.5 or qk - qd >= 8:
        return {
            "action": "keep-one-remove-other",
            "keep": keep["name"], "remove": drop["name"], "basis": bk,
            "zh": (f"保留 {keep['name']}（{_src(keep)}，依据："
                   f"{'; '.join(bk)}），删除 {drop['name']}"
                   f"（{_src(drop)}）；两者抢同一触发，留两份只会"
                   f"随机命中。若确需分工，先把 description 改成"
                   f"互斥范围再复扫。"),
            "en": (f"Keep {keep['name']} ({_src(keep)}; basis: "
                   f"{'; '.join(bk)}) and remove {drop['name']} "
                   f"({_src(drop)}); both claim the same trigger, so "
                   f"keeping both means random selection. To split "
                   f"the work instead, rewrite descriptions to "
                   f"disjoint scopes and rescan.")}
    return {
        "action": "split-triggers-or-remove-one",
        "keep": keep["name"], "basis": bk,
        "zh": (f"二选一：①分工——把 {a['name']} 与 {b['name']} 的 "
               f"description 改成互斥触发（各自写 Use when… / "
               f"Do NOT use for… 指向对方），复扫确认降为兼容；"
               f"②合并——保留信息更全的 {keep['name']}"
               f"（{_src(keep)}），删除 {drop['name']}。"),
        "en": (f"Either split: rewrite {a['name']} and {b['name']} "
               f"descriptions to mutually exclusive triggers (each "
               f"with Use when… / Do NOT use for… pointing at the "
               f"other) and rescan until compatible; or merge: keep "
               f"the more complete {keep['name']} ({_src(keep)}) "
               f"and remove {drop['name']}.")}


def _format_recommendation(skill_name, issue):
    if "missing 'name'" in issue:
        zh = (f"在 {skill_name} 的 frontmatter 补 `name: "
              f"<lowercase-hyphen-name>`，与目录名一致。")
        en = (f"Add `name: <lowercase-hyphen-name>` to "
              f"{skill_name}'s frontmatter, matching its directory.")
    elif "missing/empty 'description'" in issue:
        zh = ("补 description 并写清触发：`description: <做什么>. "
              "Use when <什么请求>.` 没有它宿主只能靠名字猜。")
        en = ("Add a description stating the trigger: "
              "`description: <what it does>. Use when <which "
              "requests>.` Without it the host can only guess "
              "from the name.")
    elif "not lowercase-hyphen" in issue:
        fixed = re.sub(r"[^a-z0-9]+", "-",
                       skill_name.lower()).strip("-")
        zh = (f"改名为小写连字符：`{fixed}`，目录名与 frontmatter "
              f"name 一起改。")
        en = (f"Rename to lowercase-hyphen `{fixed}` (directory "
              f"and frontmatter name together).")
    else:
        zh = "按提示修正 frontmatter 后复扫。"
        en = "Fix the frontmatter as noted, then rescan."
    return {"zh": zh, "en": en}


def _issue_recommendation(issue):
    text = issue.get("issue") or ""
    if text.startswith("broken reference:"):
        ref = text.split(":", 1)[1].strip()
        return {"zh": f"补上缺失文件 `{ref}`，或修正/删除这条引用；"
                      "失效引用会让宿主读到不存在的路径。",
                "en": f"Create the missing file `{ref}`, or fix/"
                      "remove the reference; a broken reference "
                      "sends the host to a nonexistent path."}
    if "broken symlink" in text:
        return {"zh": "删除这个断链，或重新指向真实技能目录。",
                "en": "Delete the broken symlink or repoint it to "
                      "the real skill directory."}
    if "duplicate path via symlink" in text or "already scanned" in text:
        return {"zh": "无需处理：同一文件重复入口，已去重。",
                "en": "No action: same file via another path, "
                      "already deduplicated."}
    if "unclosed frontmatter" in text:
        return {"zh": "给 frontmatter 补 closing `---` 行。",
                "en": "Add the closing `---` line to the "
                      "frontmatter."}
    if "bad frontmatter line" in text:
        return {"zh": "改成 `key: value` 形式（name/description）。",
                "en": "Rewrite as `key: value` (name/description)."}
    if "description very long" in text:
        return {"zh": "把 description 压到触发句（做什么+何时用），"
                      "细节移正文；超长描述每轮都占上下文。",
                "en": "Trim the description to the trigger sentence "
                      "(what + when); move detail to the body. Long "
                      "descriptions cost context every turn."}
    if "unreadable" in text:
        return {"zh": "检查文件权限/编码后复扫。",
                "en": "Fix file permissions/encoding, then rescan."}
    return {"zh": "按提示处理后复扫。",
            "en": "Address the note, then rescan."}


def _est_tokens(text):
    """Rough token estimate: ~4 chars/token ASCII, ~1.5 chars/token CJK.
    Heuristic only; runtimes tokenize differently."""
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    return math.ceil((len(text) - cjk) / 4 + cjk / 1.5)


def _budget(skills, budget_chars):
    per = []
    total_chars = total_tokens = 0
    for s in skills:
        desc = s.get("description") or ""
        total_chars += len(desc)
        total_tokens += _est_tokens(desc)
        if len(desc) > DESC_SINGLE_WARN:
            per.append({"skill": s.get("name"),
                        "issue": f"description {len(desc)} chars "
                                 f"(> {DESC_SINGLE_WARN}); runtimes load "
                                 "descriptions into context"})
    rec = None
    if total_chars > budget_chars or per:
        longest = sorted(skills,
                         key=lambda s: -len(s.get("description")
                                            or ""))[:3]
        names = ", ".join(str(s.get("name")) for s in longest)
        rec = {"zh": (f"先压最长的描述（{names}）：只留触发句，"
                      "细节移正文；仍超预算就删不用的技能。"),
               "en": (f"Trim the longest descriptions first "
                      f"({names}): keep the trigger sentence, move "
                      "detail to the body; if still over budget, "
                      "remove unused skills.")}
    return {"recommendation": rec,
            "total_description_chars": total_chars,
            "estimated_tokens": total_tokens,
            "budget_chars": budget_chars,
            "over_budget": total_chars > budget_chars,
            "long_descriptions": per}


# DSH precedence verified 2026-12-23 against the real host source
# (@deepseek-ai/dsh-skill-filesystem + dsh-skill): lower rank wins.
# project .dsh/skills=100, project .agents/skills=200, custom=300,
# ~/.dsh/skills=400, ~/.agents/skills=500, bundled=600.
DSH_RANKS = {"project-dsh": 100, "project-agents": 200,
             "dsh": 400, "agents": 500}


def _shadowing(enriched):
    by_name = {}
    for s in enriched:
        by_name.setdefault(s["name"], []).append(s)
    out = []
    for name, group in sorted(by_name.items()):
        if len(group) <= 1:
            continue
        roots = [g.get("root") for g in group]
        hosts = sorted({h for h in (_host_of(g) for g in group) if h})
        ranked = [(DSH_RANKS[g["root"]], g) for g in group
                  if g.get("root") in DSH_RANKS]
        winner = min(ranked)[1] if len(ranked) >= 2 else None
        keep, *_ = sorted(group, key=lambda g: -_quality(g)[0])
        if winner is not None:
            shadowed = [g for g in group if g is not winner
                        and g.get("root") in DSH_RANKS]
            note = ("DSH rank order verified: project .dsh (100) "
                    "< project .agents (200) < ~/.dsh (400) < "
                    "~/.agents (500), lower wins — in DSH the "
                    f"'{winner.get('root')}' copy loads, the rest "
                    "are shadowed. Other runtimes may differ.")
            others = [g for g in group
                      if g.get("root") not in DSH_RANKS]
            other_note_zh = ("；其他宿主副本（"
                             + ", ".join(_src(g) for g in others)
                             + "）不受 DSH 遮蔽影响，同步描述即可"
                             if others else "")
            other_note_en = ("; other-host copies ("
                             + ", ".join(_src(g) for g in others)
                             + ") are unaffected by DSH shadowing — "
                               "just sync descriptions"
                             if others else "")
            rec = {"action": "keep-dsh-winner-remove-shadowed",
                   "keep_source": _src(winner),
                   "remove_sources": [_src(g) for g in shadowed],
                   "zh": (f"DSH 里生效的是 {_src(winner)}；删除或"
                          f"改名被遮蔽的 "
                          f"{', '.join(_src(g) for g in shadowed)}，"
                          "否则改了也不生效" + other_note_zh + "。"),
                   "en": (f"In DSH, {_src(winner)} is the copy that "
                          f"loads; delete or rename the shadowed "
                          f"{', '.join(_src(g) for g in shadowed)} "
                          "— edits there have no effect"
                          + other_note_en + ".")}
        elif len(hosts) > 1:
            note = ("same name in different hosts "
                    f"({', '.join(hosts)}); each host loads its own "
                    "copy — drift risk, not same-host shadowing")
            rec = {"action": "cross-host-copies",
                   "keep_source": _src(keep),
                   "zh": (f"分属 {', '.join(hosts)}，各宿主加载自己"
                          "那份。都用就保留并同步 description；"
                          f"只用一个宿主就删其余副本。信息更全："
                          f"{_src(keep)}。"),
                   "en": (f"Copies live in {', '.join(hosts)}; each "
                          "host loads its own. Keep and sync "
                          "descriptions if you use them all, else "
                          "delete the unused hosts' copies. Most "
                          f"complete: {_src(keep)}.")}
        else:
            note = ("same name from multiple sources; which one a "
                    "runtime loads depends on that runtime's "
                    "directory priority — treat as shadowing "
                    "risk, not a known winner")
            rec = {"action": "keep-one-remove-rest",
                   "keep_source": _src(keep),
                   "remove_sources": [_src(g) for g in group
                                      if g is not keep],
                   "zh": (f"保留信息更全的 {_src(keep)}，删除或改名"
                          "其余同名副本；不确定谁生效时，留一份"
                          "最稳妥。"),
                   "en": (f"Keep the most complete copy "
                          f"{_src(keep)} and delete or rename the "
                          "rest; when the winner is unknown, one "
                          "copy is the safe state.")}
        out.append({
            "name": name,
            "sources": [g.get("source") for g in group],
            "roots": roots, "hosts": hosts,
            "winner_source": _src(winner) if winner else None,
            "note": note, "recommendation": rec})
    return out

def _near_duplicates(enriched):
    out = []
    for i in range(len(enriched)):
        for j in range(i + 1, len(enriched)):
            a, b = enriched[i], enriched[j]
            if a["name"] == b["name"]:
                continue
            ta, tb = a["tokens"], b["tokens"]
            if len(ta) < 4 or len(tb) < 4:
                continue
            jac = len(ta & tb) / len(ta | tb)
            if jac >= 0.8:
                keep, drop, *_ = _keep_remove(a, b)
                out.append({"a": a["name"], "b": b["name"],
                            "description_jaccard": round(jac, 3),
                            "note": "near-identical descriptions under "
                                    "different names",
                            "recommendation": {
                                "action": "keep-one-remove-other",
                                "keep": keep["name"],
                                "remove": drop["name"],
                                "zh": (f"描述几乎相同：保留 "
                                       f"{keep['name']}，删除 "
                                       f"{drop['name']}；或把两者"
                                       "改成互斥触发再复扫。"),
                                "en": (f"Near-identical descriptions: "
                                       f"keep {keep['name']}, remove "
                                       f"{drop['name']}; or rewrite "
                                       "to disjoint triggers and "
                                       "rescan.")}})
    return out


def analyze(skills, ignore=None, budget_chars=DESC_BUDGET_DEFAULT):
    """ignore: {"skills": set(names), "pairs": set((a,b) sorted)}.
    Inline suppressions on skill dicts: ignore_all (bool),
    ignore_pairs (iterable of other names)."""
    ignore = ignore or {}
    ig_skills = set(ignore.get("skills") or [])
    ig_pairs = {_pair_key(*p) for p in (ignore.get("pairs") or [])}
    enriched = [enrich(s) for s in skills]
    pairs = {"hard": [], "suspect": [], "compatible": []}
    suppressed = []
    for i in range(len(enriched)):
        for j in range(i + 1, len(enriched)):
            a, b = enriched[i], enriched[j]
            tier, reasons = classify_pair(a, b)
            if not tier:
                continue
            entry = {"a": a["name"], "b": b["name"], "tier": tier,
                     "sources": [_src(a), _src(b)],
                     "roots": [a.get("root"), b.get("root")],
                     "reasons": reasons,
                     "confidence": [a["confidence"], b["confidence"]],
                     "suggestion": _suggestion(a, b, tier),
                     "recommendation": _recommend_pair(
                         a, b, tier, reasons)}
            if (a["name"] in ig_skills or b["name"] in ig_skills
                    or _pair_key(a["name"], b["name"]) in ig_pairs
                    or a.get("ignore_all") or b.get("ignore_all")
                    or b["name"] in (a.get("ignore_pairs") or [])
                    or a["name"] in (b.get("ignore_pairs") or [])):
                suppressed.append(entry)
            else:
                pairs[tier].append(entry)
    classified = [s for s in enriched if s["primary"]]
    format_issues, danger_hints = [], []
    for s in skills:
        format_issues += [{"skill": s.get("name"), "issue": i,
                           "recommendation": _format_recommendation(
                               s.get("name") or "?", i)}
                          for i in (s.get("format_issues") or [])]
        danger_hints += [{"skill": s.get("name"), "hint": h,
                          "recommendation": {
                              "zh": "人工核对这条命令的来源；不可信"
                                    "就删除该技能或该行，可信也建议"
                                    "固定版本/校验和，不要管道直跑"
                                    "远程脚本。",
                              "en": "Review where this command comes "
                                    "from; if untrusted, remove the "
                                    "skill or the line; if trusted, "
                                    "pin a version/checksum instead "
                                    "of piping remote scripts."},
                          "note": "dangerous-pattern hint only, NOT a "
                                  "security audit; use Cisco "
                                  "skill-scanner / NVIDIA SkillSpector "
                                  "for real scanning"}
                         for h in (s.get("danger_hints") or [])]
    hard_n = len(pairs["hard"])
    suspect_n = len(pairs["suspect"])
    if hard_n:
        verdict = {"level": "conflict",
                   "zh": f"有冲突：{hard_n} 组硬冲突需处理"
                         + (f"，另 {suspect_n} 组疑似待确认"
                            if suspect_n else "") + "。",
                   "en": f"Conflicts found: {hard_n} hard pair(s) "
                         "to fix"
                         + (f", {suspect_n} suspect pair(s) to "
                            "confirm" if suspect_n else "") + "."}
    elif suspect_n:
        verdict = {"level": "suspect",
                   "zh": f"无硬冲突，但有 {suspect_n} 组疑似待人工"
                         "确认。",
                   "en": f"No hard conflicts; {suspect_n} suspect "
                         "pair(s) need manual confirmation."}
    else:
        verdict = {"level": "ok",
                   "zh": "无冲突：未发现硬冲突或疑似抢触发。",
                   "en": "No conflicts: no hard or suspect trigger "
                         "collisions found."}
    next_steps, seen_rec = [], set()
    for tier in ("hard", "suspect"):
        for entry in pairs[tier]:
            rec = entry["recommendation"]
            if rec["zh"] not in seen_rec:
                seen_rec.add(rec["zh"])
                next_steps.append(rec)
    return {
        "verdict": verdict,
        "next_steps": next_steps,
        "total": len(enriched),
        "classified": len(classified),
        "coverage": (len(classified) / len(enriched)) if enriched else 0.0,
        "unclassified": [s["name"] for s in enriched if not s["primary"]],
        "pairs": pairs,
        "suppressed": suppressed,
        "checks": {
            "shadowing": _shadowing(enriched),
            "near_duplicates": _near_duplicates(enriched),
            "budget": _budget(skills, budget_chars),
            "format_issues": format_issues,
            "danger_hints": danger_hints,
        },
        "rules_warnings": list(RULES_WARNINGS),
        "skills": [{"name": s["name"], "primary": s["primary"],
                    "secondary": s["secondary"],
                    "confidence": s["confidence"],
                    "source": s.get("source"), "root": s.get("root"),
                    "objects": sorted(s["objects"])} for s in enriched],
    }


# ---------------------------------------------------------------- scanning
def _parse_frontmatter(text):
    """Tolerant frontmatter parse. Returns (fields, warnings)."""
    warnings = []
    if not text.startswith("---"):
        return {}, warnings
    m = re.match(r"^---[ \t]*\n(.*?)\n---[ \t]*\n", text, re.S)
    if not m:
        return {}, ["unclosed frontmatter (bad YAML?)"]
    # Optional PyYAML if installed; any failure falls back to the
    # tolerant parser below. Zero-dependency by default.
    try:
        import yaml  # type: ignore
        data = yaml.safe_load(m.group(1))
        if isinstance(data, dict):
            return {str(k): (v if isinstance(v, str) else
                             "" if v is None else str(v))
                    for k, v in data.items()
                    if not isinstance(v, (dict, list))}, warnings
    except Exception:
        pass
    fields, current = {}, None
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] in " \t" and current:  # continuation / block scalar
            fields[current] = (fields[current] + " " + line.strip()).strip()
            continue
        kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not kv:
            warnings.append(f"bad frontmatter line: {line.strip()[:60]!r}")
            continue
        current = kv.group(1)
        val = kv.group(2).strip().strip("'\"")
        if val in (">", "|", ">-", "|-"):
            val = ""
        fields[current] = val
    return fields, warnings


def _broken_refs(skill_dir, text):
    broken = []
    refs = re.findall(r"\]\(([^)\s]+)\)", text)
    refs += re.findall(r"`((?:references|scripts|assets)/[^`\s]+)`", text)
    for ref in refs:
        if ref.startswith(("http://", "https://", "#", "mailto:", "/",
                           "~/", "...")) or "://" in ref or "<" in ref \
                or re.match(r"^[a-z][a-z0-9+.-]*:", ref):
            continue
        target = os.path.normpath(os.path.join(skill_dir, ref.split("#")[0]))
        if not os.path.exists(target):
            broken.append(ref)
    return broken



def _danger_hints(text):
    return [label for pat, label in DANGER_PATTERNS
            if re.search(pat, text, re.I)]


def _format_issues(entry, fields, has_frontmatter, name, desc):
    out = []
    if has_frontmatter:
        if not fields.get("name"):
            out.append("frontmatter missing 'name' (fell back to "
                       "directory/file name)")
        if not desc:
            out.append("frontmatter missing/empty 'description' "
                       "(trigger judgement degraded to name/title)")
    if name and not NAME_RE.match(name):
        out.append(f"name {name!r} is not lowercase-hyphen "
                   "(some runtimes require ^[a-z0-9-]+$; others allow "
                   "more — warning only)")
    return out


def _inline_ignores(text):
    ignore_all = bool(re.search(r"triggercheck:\s*ignore(?![-\w])", text))
    pairs = re.findall(r"triggercheck:\s*ignore-pair\s+([^\s>]+)", text)
    return ignore_all, pairs


def scan_dir(root, root_label=None):
    """Scan a skills root: subdirs with SKILL.md, flat *.md, symlinks."""
    skills, issues = [], []
    if not os.path.isdir(root):
        raise ValueError(f"not a directory: {root}")
    seen_real = set()
    for entry in sorted(os.listdir(root)):
        path = os.path.join(root, entry)
        skill_md, skill_dir, is_link = None, path, os.path.islink(path)
        if os.path.isdir(path):
            cand = os.path.join(path, "SKILL.md")
            if os.path.isfile(cand):
                skill_md = cand
        elif entry.lower().endswith(".md") and os.path.isfile(path):
            skill_md, skill_dir = path, root
        elif is_link and not os.path.exists(path):
            issues.append({"skill": entry, "issue": "broken symlink"})
            continue
        if not skill_md:
            continue
        real = os.path.realpath(skill_md)
        if real in seen_real:
            issues.append({"skill": entry,
                           "issue": "duplicate path via symlink, skipped"})
            continue
        seen_real.add(real)
        try:
            with open(skill_md, encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError as e:
            issues.append({"skill": entry, "issue": f"unreadable: {e}"})
            continue
        fields, warnings = _parse_frontmatter(text)
        for w in warnings:
            issues.append({"skill": entry, "issue": w})
        h1 = re.search(r"^#\s+(.+)$", text, re.M)
        name = fields.get("name") or (
            entry[:-3] if entry.lower().endswith(".md") else entry)
        desc = fields.get("description") or ""
        if len(desc) > DESC_SINGLE_WARN:
            issues.append({"skill": name,
                           "issue": f"description very long ({len(desc)} "
                                    f"chars); only first {DESC_LIMIT} used"})
        broken = _broken_refs(skill_dir, text)
        for ref in broken:
            issues.append({"skill": name, "issue": f"broken reference: {ref}"})
        ignore_all, ignore_pairs = _inline_ignores(text)
        skills.append({
            "name": name, "source": path, "root": root_label or root,
            "description": desc,
            "whenToUse": fields.get("whenToUse") or fields.get("when_to_use") or "",
            "title": h1.group(1).strip() if h1 else "",
            "symlink": is_link,
            "format_issues": _format_issues(
                entry, fields, text.startswith("---"), name, desc),
            "danger_hints": _danger_hints(text),
            "broken_refs": broken,
            "ignore_all": ignore_all, "ignore_pairs": ignore_pairs,
        })
    return skills, issues


# ------------------------------------------------------------- discovery
DEFAULT_ROOTS = [
    ("claude-code", "~/.claude/skills"),
    ("agents", "~/.agents/skills"),
    ("codex", "~/.codex/skills"),
    ("gemini", "~/.gemini/skills"),
    ("dsh", "~/.dsh/skills"),
]
PROJECT_ROOTS = [
    ("project-claude", ".claude/skills"),
    ("project-agents", ".agents/skills"),
    ("project-codex", ".codex/skills"),
    ("project-gemini", ".gemini/skills"),
    ("project-dsh", ".dsh/skills"),
]


def discover_roots(home=None, cwd=None, include_project=True):
    """Candidate skill roots with existence flags. Order is discovery
    order only; it does NOT assert any runtime's load priority.
    DSH user roots follow the host: $DSH_HOME/skills and
    $DSH_AGENTS_HOME/skills override ~/.dsh/skills / ~/.agents/skills
    (verified against @deepseek-ai/dsh-skill-filesystem 0.3.0-rc.2);
    an explicit `home` argument wins over the environment (tests)."""
    explicit_home = home is not None
    home = home or os.path.expanduser("~")
    cwd = cwd or os.getcwd()
    out, seen = [], set()
    cands = []
    for label, p in DEFAULT_ROOTS:
        if not explicit_home and label == "dsh" \
                and os.environ.get("DSH_HOME"):
            cands.append((label, os.path.join(
                os.environ["DSH_HOME"], "skills")))
        elif not explicit_home and label == "agents" \
                and os.environ.get("DSH_AGENTS_HOME"):
            cands.append((label, os.path.join(
                os.environ["DSH_AGENTS_HOME"], "skills")))
        else:
            cands.append((label, os.path.join(home, p[2:])))
    if include_project:
        cands += [(label, os.path.join(cwd, p)) for label, p in PROJECT_ROOTS]
    for label, path in cands:
        real = os.path.realpath(path)
        if real in seen:
            continue
        seen.add(real)
        out.append({"label": label, "path": path,
                    "exists": os.path.isdir(path)})
    return out


def scan_paths(paths):
    """Scan several roots; dedupe identical files across roots, keep
    same-name skills from different roots (shadowing signal)."""
    skills, issues, seen_real = [], [], {}
    for path in paths:
        label = path if isinstance(path, str) else path.get("label")
        root = path if isinstance(path, str) else path.get("path")
        sub_skills, sub_issues = scan_dir(root, root_label=label)
        issues += sub_issues
        for s in sub_skills:
            md = s["source"] if s["source"].lower().endswith(".md") \
                else os.path.join(s["source"], "SKILL.md")
            real = os.path.realpath(md)
            if real in seen_real:
                issues.append({"skill": s["name"],
                               "issue": "same file already scanned via "
                                        f"{seen_real[real]}, skipped"})
                continue
            seen_real[real] = label
            skills.append(s)
    return skills, issues


def load_ignore(path):
    """Ignore file: JSON {"skills": [...], "pairs": [[a, b], ...]} or
    plain lines: 'name' or 'a::b' (# comments allowed)."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    skills, pairs = set(), set()
    if text.lstrip().startswith("{"):
        data = json.loads(text)
        skills = set(data.get("skills") or [])
        pairs = {_pair_key(p[0], p[1]) for p in (data.get("pairs") or [])
                 if isinstance(p, (list, tuple)) and len(p) == 2}
    else:
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "::" in line:
                a, b = line.split("::", 1)
                pairs.add(_pair_key(a.strip(), b.strip()))
            else:
                skills.add(line)
    return {"skills": skills, "pairs": pairs}


# ---------------------------------------------------------------- output
TIER_LABEL = {"hard": "硬冲突 hard", "suspect": "疑似 suspect (候选清单)",
              "compatible": "兼容 compatible"}


def render(result, issues, fmt, explain):
    if fmt == "json":
        enriched_issues = [{**i,
                            "recommendation":
                                _issue_recommendation(i)}
                           for i in issues]
        return json.dumps({**result, "issues": enriched_issues},
                          ensure_ascii=False, indent=2)
    md = fmt == "markdown"
    h = (lambda t: f"## {t}") if md else (lambda t: f"== {t} ==")
    lines = []
    verdict = result.get("verdict") or {}
    if verdict:
        lines.append(f"结论 verdict: {verdict.get('zh', '')} "
                     f"{verdict.get('en', '')}")
    lines.append(f"skills: {result['total']}, classified: "
                 f"{result['classified']} "
                 f"({result['coverage']:.0%} coverage)")
    for w in result.get("rules_warnings") or []:
        lines.append(f"warning: {w}")
    for tier in ("hard", "suspect", "compatible"):
        items = result["pairs"][tier]
        lines += ["", h(f"{TIER_LABEL[tier]} ({len(items)})")]
        for p in items:
            lines.append(f"- {p['a']} <-> {p['b']}")
            if explain:
                for r in p["reasons"]:
                    lines.append(f"    · {r}")
                if p.get("suggestion"):
                    lines.append(f"    → {p['suggestion']}")
            rec = p.get("recommendation") or {}
            if tier != "compatible" and rec:
                lines.append(f"    推荐操作: {rec.get('zh', '')}")
                lines.append(f"    Action: {rec.get('en', '')}")
    checks = result.get("checks") or {}
    if checks.get("shadowing"):
        lines += ["", h(f"shadowing 同名遮蔽 ({len(checks['shadowing'])})")]
        for s in checks["shadowing"]:
            lines.append(f"- {s['name']}: {s['sources']}")
            lines.append(f"    · {s['note']}")
            rec = s.get("recommendation") or {}
            if rec:
                lines.append(f"    推荐操作: {rec.get('zh', '')}")
                lines.append(f"    Action: {rec.get('en', '')}")
    if checks.get("near_duplicates"):
        lines += ["", h("near-duplicates 近重复 "
                        f"({len(checks['near_duplicates'])})")]
        for s in checks["near_duplicates"]:
            lines.append(f"- {s['a']} <-> {s['b']} "
                         f"(jaccard {s['description_jaccard']})")
            rec = s.get("recommendation") or {}
            if rec:
                lines.append(f"    推荐操作: {rec.get('zh', '')}")
                lines.append(f"    Action: {rec.get('en', '')}")
    budget = checks.get("budget") or {}
    if budget:
        lines += ["", h("budget 集合预算"),
                  f"- descriptions total {budget['total_description_chars']}"
                  f" chars (~{budget['estimated_tokens']} tokens est.), "
                  f"budget {budget['budget_chars']}"
                  + ("  OVER BUDGET" if budget["over_budget"] else "")]
        for i in budget.get("long_descriptions") or []:
            lines.append(f"- {i['skill']}: {i['issue']}")
        if budget.get("recommendation"):
            rec = budget["recommendation"]
            lines.append(f"    推荐操作: {rec['zh']}")
            lines.append(f"    Action: {rec['en']}")
    for key, title in (("format_issues", "format 基础格式"),
                       ("danger_hints", "danger hints 危险模式提示"
                        " (非安全审计)")):
        if checks.get(key):
            lines += ["", h(f"{title} ({len(checks[key])})")]
            for i in checks[key]:
                lines.append(f"- {i['skill']}: "
                             f"{i.get('issue') or i.get('hint')}")
                rec = i.get("recommendation") or {}
                if rec:
                    lines.append(f"    推荐操作: {rec.get('zh', '')}")
                    lines.append(f"    Action: {rec.get('en', '')}")
    if result.get("suppressed"):
        lines += ["", f"suppressed by ignore: {len(result['suppressed'])}"]
    if result["unclassified"]:
        lines += ["", h(f"unclassified ({len(result['unclassified'])})"),
                  ", ".join(result["unclassified"]),
                  "    推荐操作: 给这些技能补 description 写清触发"
                  "（做什么 + Use when 什么请求），否则无法判断冲突，"
                  "宿主也只能靠名字猜。",
                  "    Action: add a description stating the "
                  "trigger (what it does + Use when which requests); "
                  "without it conflicts cannot be judged and the "
                  "host can only guess from the name."]
    if issues:
        lines += ["", h(f"issues ({len(issues)})")]
        for i in issues:
            lines.append(f"- {i['skill']}: {i['issue']}")
            rec = _issue_recommendation(i)
            lines.append(f"    推荐操作: {rec['zh']}")
            lines.append(f"    Action: {rec['en']}")
    return "\n".join(lines)


def _add_common(ap):
    ap.add_argument("--format", choices=["text", "markdown", "json"],
                    default="text")
    ap.add_argument("--json", action="store_true", help="JSON output")
    ap.add_argument("--markdown", action="store_true",
                    help="Markdown output")
    ap.add_argument("--explain", action="store_true",
                    help="show verdict reasons + fix suggestions "
                         "(always in JSON)")
    ap.add_argument("--ignore", metavar="FILE",
                    help="ignore file (JSON or lines: name / a::b)")
    ap.add_argument("--rules", metavar="FILE",
                    help="alternate rules.json")
    ap.add_argument("--budget-chars", type=int,
                    default=DESC_BUDGET_DEFAULT,
                    help="total description char budget")
    ap.add_argument("--strict", action="store_true",
                    help="exit 1 also on suspect pairs / format issues / "
                         "danger hints / over budget")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("-h", "--help", "help"):
        print("""usage: triggercheck {scan,check} [paths ...] [options]

Set-level trigger-collision check for installed agent skills.
Hard tier is trustworthy; suspect tier is a candidate list,
not a verdict. Read-only, offline, zero dependencies.

commands:
  scan [paths ...]   scan skill roots (default: auto-discover
                     ~/.claude/skills, ~/.agents/skills,
                     ~/.codex/skills, ~/.gemini/skills,
                     ~/.dsh/skills + project dirs)
  check [paths ...]  same as scan (alias)
  scan --help        all options (--explain/--json/--markdown,
                     --ignore, --rules, --budget-chars, --strict)

legacy: triggercheck [inventory.json] | --scan DIR
exit codes: 0 no hard clash, 1 hard clash (or --strict findings),
2 input/usage error""")
        return 0
    if argv and argv[0] in ("-V", "--version"):
        print("triggercheck 0.1.0")
        return 0
    # legacy form: triggercheck.py [inventory.json] [--scan DIR] ...
    if not argv or argv[0] not in ("scan", "check"):
        return _main_legacy(argv)
    cmd, rest = argv[0], argv[1:]
    ap = argparse.ArgumentParser(
        prog=f"triggercheck {cmd}",
        description="Set-level trigger-collision check for installed "
                    "agent skills. Hard tier is trustworthy; suspect "
                    "tier is a candidate list, not a verdict.")
    ap.add_argument("paths", nargs="*",
                    help="skill roots to scan (default: auto-discover "
                         "~/.claude/skills, ~/.agents/skills, "
                         "~/.codex/skills, ~/.gemini/skills, "
                         "~/.dsh/skills + project dirs)")
    ap.add_argument("--inventory", metavar="FILE",
                    help="inventory JSON instead of scanning ('-' stdin)")
    ap.add_argument("--no-project", action="store_true",
                    help="auto-discovery: skip project-level dirs")
    _add_common(ap)
    args = ap.parse_args(rest)
    fmt = "json" if args.json else "markdown" if args.markdown \
        else args.format
    try:
        if args.rules:
            set_rules(args.rules)
        ignore = load_ignore(args.ignore) if args.ignore else None
        issues = []
        if args.inventory:
            if args.inventory == "-":
                skills = json.load(sys.stdin)
            else:
                with open(args.inventory, encoding="utf-8") as f:
                    skills = json.load(f)
            if not isinstance(skills, list):
                raise ValueError("inventory must be a JSON array")
        else:
            if args.paths:
                roots = [{"label": p, "path": p} for p in args.paths]
            else:
                roots = [r for r in discover_roots(
                    include_project=not args.no_project) if r["exists"]]
                if not roots:
                    print("error: no skill roots found; pass paths "
                          "explicitly", file=sys.stderr)
                    return 2
            skills, issues = scan_paths(roots)
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    result = analyze(skills, ignore=ignore,
                     budget_chars=args.budget_chars)
    print(render(result, issues, fmt, args.explain))
    if result["pairs"]["hard"]:
        return 1
    if args.strict and (result["pairs"]["suspect"]
                         or result["checks"]["format_issues"]
                         or result["checks"]["danger_hints"]
                         or result["checks"]["budget"]["over_budget"]):
        return 1
    return 0


def _main_legacy(argv):
    ap = argparse.ArgumentParser(prog="triggercheck")
    ap.add_argument("input", nargs="?",
                    help="inventory JSON file, '-' for stdin")
    ap.add_argument("--scan", metavar="DIR", help="scan a skills directory")
    _add_common(ap)
    args = ap.parse_args(argv)
    fmt = "json" if args.json else "markdown" if args.markdown \
        else args.format
    issues = []
    try:
        if args.rules:
            set_rules(args.rules)
        ignore = load_ignore(args.ignore) if args.ignore else None
        if args.scan:
            skills, issues = scan_dir(args.scan)
        elif args.input == "-":
            skills = json.load(sys.stdin)
        elif args.input:
            with open(args.input, encoding="utf-8") as f:
                skills = json.load(f)
        else:
            ap.print_usage(sys.stderr)
            return 2
        if not isinstance(skills, list):
            raise ValueError("inventory must be a JSON array")
    except (OSError, ValueError, json.JSONDecodeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    result = analyze(skills, ignore=ignore,
                     budget_chars=args.budget_chars)
    print(render(result, issues, fmt, args.explain))
    return 1 if result["pairs"]["hard"] else 0


if __name__ == "__main__":
    sys.exit(main())

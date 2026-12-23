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
    return (f"Use when the request is about {scope_a}; do NOT use "
            f"for {scope_b} — use {b['name']} instead. "
            f"(mirror this boundary in {b['name']})")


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
    return {"total_description_chars": total_chars,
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
        if len(group) > 1:
            roots = [g.get("root") for g in group]
            ranked = [(DSH_RANKS[r], r) for r in roots if r in DSH_RANKS]
            if len(ranked) >= 2:
                winner = min(ranked)[1]
                note = ("DSH rank order verified: project .dsh (100) "
                        "< project .agents (200) < ~/.dsh (400) < "
                        "~/.agents (500), lower wins — in DSH the "
                        f"'{winner}' copy loads, the rest are shadowed. "
                        "Other runtimes may differ.")
            else:
                note = ("same name from multiple sources; which one a "
                        "runtime loads depends on that runtime's "
                        "directory priority — treat as shadowing "
                        "risk, not a known winner")
            out.append({
                "name": name,
                "sources": [g.get("source") for g in group],
                "roots": roots,
                "note": note})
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
                out.append({"a": a["name"], "b": b["name"],
                            "description_jaccard": round(jac, 3),
                            "note": "near-identical descriptions under "
                                    "different names"})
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
                     "reasons": reasons,
                     "confidence": [a["confidence"], b["confidence"]],
                     "suggestion": _suggestion(a, b, tier)}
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
        format_issues += [{"skill": s.get("name"), "issue": i}
                          for i in (s.get("format_issues") or [])]
        danger_hints += [{"skill": s.get("name"), "hint": h,
                          "note": "dangerous-pattern hint only, NOT a "
                                  "security audit; use Cisco "
                                  "skill-scanner / NVIDIA SkillSpector "
                                  "for real scanning"}
                         for h in (s.get("danger_hints") or [])]
    return {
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
    order only; it does NOT assert any runtime's load priority."""
    home = home or os.path.expanduser("~")
    cwd = cwd or os.getcwd()
    out, seen = [], set()
    cands = [(label, os.path.join(home, p[2:]))
             for label, p in DEFAULT_ROOTS]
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
        return json.dumps({**result, "issues": issues},
                          ensure_ascii=False, indent=2)
    md = fmt == "markdown"
    h = (lambda t: f"## {t}") if md else (lambda t: f"== {t} ==")
    lines = [f"skills: {result['total']}, classified: "
             f"{result['classified']} ({result['coverage']:.0%} coverage)"]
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
    checks = result.get("checks") or {}
    if checks.get("shadowing"):
        lines += ["", h(f"shadowing 同名遮蔽 ({len(checks['shadowing'])})")]
        for s in checks["shadowing"]:
            lines.append(f"- {s['name']}: {s['sources']}")
            lines.append(f"    · {s['note']}")
    if checks.get("near_duplicates"):
        lines += ["", h("near-duplicates 近重复 "
                        f"({len(checks['near_duplicates'])})")]
        for s in checks["near_duplicates"]:
            lines.append(f"- {s['a']} <-> {s['b']} "
                         f"(jaccard {s['description_jaccard']})")
    budget = checks.get("budget") or {}
    if budget:
        lines += ["", h("budget 集合预算"),
                  f"- descriptions total {budget['total_description_chars']}"
                  f" chars (~{budget['estimated_tokens']} tokens est.), "
                  f"budget {budget['budget_chars']}"
                  + ("  OVER BUDGET" if budget["over_budget"] else "")]
        for i in budget.get("long_descriptions") or []:
            lines.append(f"- {i['skill']}: {i['issue']}")
    for key, title in (("format_issues", "format 基础格式"),
                       ("danger_hints", "danger hints 危险模式提示"
                        " (非安全审计)")):
        if checks.get(key):
            lines += ["", h(f"{title} ({len(checks[key])})")]
            for i in checks[key]:
                lines.append(f"- {i['skill']}: "
                             f"{i.get('issue') or i.get('hint')}")
    if result.get("suppressed"):
        lines += ["", f"suppressed by ignore: {len(result['suppressed'])}"]
    if result["unclassified"]:
        lines += ["", h(f"unclassified ({len(result['unclassified'])})"),
                  ", ".join(result["unclassified"])]
    if issues:
        lines += ["", h(f"issues ({len(issues)})")]
        for i in issues:
            lines.append(f"- {i['skill']}: {i['issue']}")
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

<p align="center">
  <img src="assets/banner.svg" alt="triggercheck — Two skills. One trigger. Who answers?" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Ade-hale/triggercheck/actions/workflows/test.yml"><img src="https://github.com/Ade-hale/triggercheck/actions/workflows/test.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-%E2%89%A53.10-blue" alt="Python ≥ 3.10">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License: MIT">
  <img src="https://img.shields.io/badge/dependencies-zero-brightgreen" alt="Zero dependencies">
</p>

<p align="center">English · <a href="README.zh-CN.md">中文</a></p>

**triggercheck** checks whether the agent skills you already have
installed fight over the same prompts.

Skills accumulate quietly. One books flights, another books hotels, a
third books "trips" — and one morning you ask for a hotel and the
flight skill answers, or nothing answers at all because two
descriptions claim the same sentence and the runtime picks the wrong
one. Most skill tools grade one skill at a time (format, quality,
security) or help you install more of them. triggercheck looks at the
*set*: pairs that claim the same triggers, pairs that merely look
similar but produce different artifacts (docx vs pptx), same-name
shadowing across roots, broken references, and the description budget
your whole set charges every session.

Read-only, offline, zero dependencies (PyYAML used if present, never
required). Nothing is uploaded, nothing is modified, nothing is
disabled.

> 📌 Status: v0.1.0. Source install for now — not yet on PyPI.
> 📖 Docs: [Manual](docs/manual.md) ·
> [Per-product setup](docs/products.md)

## 🎯 The one thing to know about the report

Pairs are graded in three tiers, and they do not mean the same thing:

| Tier | Meaning | What to do |
|---|---|---|
| **hard 硬冲突** | Trustworthy: same capability + overlapping object + shared strong trigger, duplicate-name shadowing, or opposite polarity inside one capability | Fix a description with the boundary sentence in the report, or uninstall one |
| **suspect 疑似** | A candidate list, not a verdict: adjacent capabilities, unknown object on one side, low-confidence input | Read the `--explain` reasons; if it is fine, suppress it with ignore |
| **compatible 兼容** | Same family, disjoint artifacts — deliberately not flagged | Nothing |

On a frozen holdout set the hard tier was 5/5 precise and suspect
candidates were ~60% real adjacencies (small sample — see Honest
limits). Hard means act; suspect means look.

The report opens with a verdict (conflicts / suspects / clean) and
every finding — hard, suspect, shadowing, near-duplicates, format,
broken references — carries a bilingual recommended action: which
copy to keep (with the basis), which to remove or rename, how to
split triggers, or the exact ignore line. DSH shadowing names the
rank winner; same-name copies in different hosts (e.g. DSH vs
Gemini) are flagged as drift risk, not blindly deleted. Reasons
come with `--explain` (always in JSON), plus a boundary sentence
you can paste into a description.

## 🔍 How it works

```mermaid
flowchart LR
    A["🧩 Installed skills<br/>Claude / Codex / DSH / agents"] --> B["🔎 Discover<br/>frontmatter, fallback name+title"]
    B --> C["🏷️ Classify<br/>60 capability domains, objects, polarity"]
    C --> D{"⚖️ Pairwise verdict"}
    D -->|"hard"| E["🔴 Fix the boundary<br/>or uninstall one"]
    D -->|"suspect"| F["🟡 Candidate list<br/>read reasons, ignore if fine"]
    D -->|"compatible"| G["🟢 Coexists<br/>different artifacts"]
```

Rule tables (60 capability domains, objects, polarity pairs, verb
classes, EN+中文 trigger phrases) live in
`src/triggercheck/rules.json` — data, not code; contributions of
generic capability domains are welcome, per-skill keywords are not.
Bare meta words (skill/search/publish/context) never classify on
their own. Only the first 240 chars of a description participate;
body text never does. Skills without frontmatter fall back to
name+title at low confidence and are capped at suspect — they can
never produce a hard verdict.

## 🚀 Quick start

```sh
git clone https://github.com/Ade-hale/triggercheck
cd triggercheck
pip install .            # or: pipx install .
triggercheck scan        # auto-discover ~/.claude/skills,
                         # ~/.agents/skills, ~/.codex/skills,
                         # ~/.dsh/skills + project-level dirs

triggercheck scan ~/.claude/skills ~/.dsh/skills --explain
triggercheck check ./my-skills --markdown
triggercheck scan --json > report.json
triggercheck check --inventory inventory.json
python3 triggercheck.py scan   # no install, from the checkout
```

Exit codes: `0` no hard clash, `1` hard clash found (with `--strict`,
also suspect/format/danger/budget findings), `2` input/usage error.

Suppress known pairs with `--ignore FILE` (JSON
`{"skills": [...], "pairs": [["a", "b"]]}` or plain lines `name` /
`a::b`; entries match literally, no glob), or inline in a SKILL.md:
`<!-- triggercheck: ignore -->` /
`<!-- triggercheck: ignore-pair other-name -->`. Suppressed pairs are
counted in the report, never silently dropped.

## 🧪 What else it checks

- **Shadowing**: same skill name from multiple roots. Which copy a
  runtime loads depends on that runtime's directory priority (DSH rank
  order not yet verified) — reported as a risk, not a known winner.
- **Near-duplicates**: near-identical descriptions under different
  names.
- **Broken references**: `references/…`, `scripts/…` paths and relative
  links that don't exist.
- **Set budget**: total description chars + rough token estimate
  (descriptions are loaded into context; a huge set taxes every
  session), per-skill overlong descriptions. `--budget-chars N`.
- **Basic format**: missing `name`/`description` frontmatter,
  non-lowercase-hyphen names (warning only — some runtimes allow more).
- **Dangerous-pattern hints**: `curl … | bash` and friends. This is a
  hint layer, **not a security audit** — for real scanning use
  [Cisco skill-scanner](https://github.com/cisco-ai-defense/skill-scanner)
  or NVIDIA SkillSpector.

## 📊 Real runs

Measured 2026-12-19, read-only, on real installed sets:

| Set | Skills | Classified | Hard | Suspect | Compatible |
|---|---|---|---|---|---|
| Large real set (no frontmatter, name+title fallback) | 59 | 54 (92%) | 0 | 12 | 2 |
| Custom skills (underscore names, long English titles) | 3 | 0 (0%) | 0 | 0 | 0 |
| Single PR-preflight skill | 1 | 0 | 0 | 0 | 0 |

The 12 suspects in the large set are mostly low-confidence fallback
products — booking neighbours (experience vs flight), finance pairs,
fitness pairs — exactly the "worth a look" shape the tier exists for.
The 0% rows are honest misses: underscore naming plus long titles do
not classify, and the tool says so instead of guessing.

```
skills: 59, classified: 54 (92% coverage)

== 硬冲突 hard (0) ==

== 疑似 suspect (候选清单) (12) ==
- experience-booking <-> flight-booking
    · adjacent capabilities '体验预订' / '航班' in family 'travel'
    · shared task verb(s): book
    → Use when the request is about 体验预订; do NOT use for
      flight (航班) — use flight-booking instead.
...
== budget 集合预算 ==
- descriptions total 0 chars (~0 tokens est.), budget 20000
```

## 🛡️ Honest limits

- Validation is small-sample: hard-tier precision 5/5 on a frozen
  28-skill holdout, 4/4 on two regression sets; suspect candidate
  precision ~60% on holdout. Numbers, labels and method:
  `evaluate.py` + the tuning report in the project notes.
- Suspect false-alarm shapes, by class: adjacent capabilities that
  are intentionally separate (flight vs hotel), low-confidence
  no-frontmatter fallback, polysemy (home = smart-home vs
  house-hunting), generic suffixes (helper), synonym verbs not in
  the table (generate vs create).
- Known misses: name/description keyword stuffing past the first
  240 chars, underscore names with long titles (0% coverage above),
  polarity negation ("read-only, never edit") not parsed.
- Not a security scanner, not an installer/syncer, not a registry.
  It never modifies or disables skills.

## 🛠️ Development

```sh
python3 -m unittest discover tests   # 61 tests: boundary, realistic
                                     # sets, skeleton, regression
python3 evaluate.py                  # A/B/C regression + holdout D
```

MIT.

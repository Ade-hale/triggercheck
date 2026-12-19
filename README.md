# triggercheck

> Hard trigger conflicts you can trust; suspect pairs as a candidate list.
> 中文版：[README.zh-CN.md](README.zh-CN.md) · Manual: [docs/manual.md](docs/manual.md)

**Check whether your installed agent skills fight over the same prompts.**

Most skill tools grade one skill at a time (format, quality, security)
or help you install more of them. triggercheck looks at the *set* you
already have installed and reports pairs that claim the same triggers —
plus pairs that look similar but are actually fine because they produce
different artifacts (docx vs pptx).

Read-only, offline, zero dependencies (PyYAML used if present, never
required). Nothing is uploaded, nothing is modified.

## The one thing to know about the report

Pairs are graded in three tiers, and they do not mean the same thing:

- **hard 硬冲突 — trustworthy.** Same capability + overlapping object
  + shared strong trigger, duplicate-name shadowing, or opposite
  polarity inside one capability. On a frozen holdout set the hard
  tier was 5/5 precise (small sample — see Honest limits).
- **suspect 疑似 — a candidate list, not a verdict.** Adjacent
  capabilities (search vs deep research), unknown object on one side,
  low-confidence input. On the same holdout set only ~60% of suspect
  candidates were real adjacencies. Treat suspect as "worth a look",
  never as "these conflict".
- **compatible 兼容.** Same family, disjoint artifacts. Listed so you
  can see what was deliberately *not* flagged.

Every verdict carries its reasons (`--explain`, always in JSON) and a
template boundary sentence you can paste into a description:
*"Use when the request is about X; do NOT use for Y — use \<sibling\>
instead."*

## Usage

```sh
# auto-discover ~/.claude/skills, ~/.agents/skills, ~/.codex/skills,
# ~/.dsh/skills + project-level dirs
triggercheck scan

# explicit roots (any mix)
triggercheck scan ~/.claude/skills ~/.dsh/skills --explain
triggercheck check ./my-skills --markdown
triggercheck scan --json > report.json

# inventory JSON instead of scanning
triggercheck check --inventory inventory.json

# without installing, from a checkout:
python3 triggercheck.py scan ~/.claude/skills --explain
```

Exit codes: `0` no hard clash, `1` hard clash found (with `--strict`,
also suspect/format/danger/budget findings), `2` input/usage error.

Suppress known pairs with `--ignore FILE` (JSON
`{"skills": [...], "pairs": [["a", "b"]]}` or plain lines `name` /
`a::b`), or inline in a SKILL.md:
`<!-- triggercheck: ignore -->` /
`<!-- triggercheck: ignore-pair other-name -->`. Suppressed pairs are
counted in the report, never silently dropped.

## What else it checks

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

## Example

Real run over a 59-skill directory (no frontmatter, name+title
fallback, 2026-12-19): 92% classified, 0 hard, 12 suspect candidates.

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

## How it decides

Rule tables (60 capability domains, objects, polarity pairs, verb
classes, EN+中文 trigger phrases) live in
`src/triggercheck/rules.json` — data, not code; contributions of
generic capability domains are welcome, per-skill keywords are not.
Bare meta words (skill/search/publish/context) never classify on
their own. Only the first 240 chars of a description participate;
body text never does. Skills without frontmatter fall back to
name+title at low confidence and are capped at suspect.

## Honest limits

- Validation is small-sample: hard-tier precision 5/5 on a frozen
  28-skill holdout, 4/4 on two regression sets; suspect candidate
  precision ~60% on holdout. Numbers, labels and method:
  `evaluate.py` + the tuning report in the project notes.
- Known miss/false-alarm modes: name/description keyword stuffing,
  synonym verbs not in the table (generate vs create), generic
  suffixes (helper), polysemy (home = smart-home vs house-hunting),
  polarity negation ("read-only, never edit") not parsed.
- Not a security scanner, not an installer/syncer, not a registry.
  It never modifies or disables skills.

## Development

```sh
python3 -m unittest discover tests   # boundary + skeleton tests
python3 evaluate.py                  # A/B/C regression + holdout D
```

MIT.

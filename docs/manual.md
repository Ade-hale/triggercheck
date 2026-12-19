# triggercheck manual

> 中文版：[manual.zh-CN.md](manual.zh-CN.md) · Overview:
> [../README.md](../README.md) ·
> Per-product setup: [products.md](products.md)

Check whether your installed agent skills fight over the same
prompts. Read-only, offline, zero dependencies; never uploads,
modifies, or disables a skill. Two skills, one trigger — find out
who answers before your users do.

## Contents

- [The three tiers (read this first)](#the-three-tiers-read-this-first)
- [How it triggers](#how-it-triggers)
- [Install](#install-current-state-honestly)
- [Quick start](#quick-start)
- [Commands](#commands)
- [Reading the report](#reading-the-report)
- [Configuration: editable / warned / locked](#configuration-editable--warned--locked)
- [Appealing false positives (ignore)](#appealing-false-positives-ignore)
- [How it decides](#how-it-decides)
- [Honest limits](#honest-limits)
- [FAQ](#faq)

## The three tiers (read this first)

| Tier | Meaning | What to do |
|---|---|---|
| hard | Trustworthy: same capability + overlapping object + shared strong trigger / duplicate-name shadowing / polarity clash | Apply the boundary sentence from the report, or remove one |
| suspect | Candidate list, not a verdict (~60% real adjacencies on holdout) | Review `--explain` reasons; ignore pairs you confirm are fine |
| compatible | Same family, disjoint artifacts, deliberately not flagged | Nothing |

Hard is an action signal; suspect only means "worth a look".
Deleting skills over suspect pairs is the most common misuse.

## How it triggers

| Mode | When | Notes |
|---|---|---|
| Manual CLI | You run the command | `triggercheck scan`, the common case |
| Agent-invoked | Installed as a skill; the agent runs it when you ask why a skill triggered wrongly or never triggers | The agent only reads the report; it never edits skills without your approval |
| CI / scheduled | Your own pipeline | `--strict` makes suspect findings exit 1 too |

No daemon, nothing scans until wired up, and every outward action
(editing a description, uninstalling) stays a human decision. The
tool itself never performs them.

## Install (current state, honestly)

Not on PyPI yet; install from source:

```sh
git clone https://github.com/Ade-hale/triggercheck
cd triggercheck
pip install .            # or pipx install .
triggercheck --version
# or without installing:
python3 triggercheck.py scan
```

Python ≥ 3.10. PyYAML optional (used for frontmatter if present,
tolerant built-in parser otherwise). Per-product locations and
invocation differences: [products.md](products.md).

## Quick start

```sh
triggercheck scan                 # auto-discover known dirs
triggercheck scan --explain       # reasons + boundary sentences
triggercheck scan ~/.claude/skills ~/.dsh/skills
triggercheck check ./my-skills --markdown
triggercheck scan --json > report.json
```

Auto-discovery: `~/.claude/skills`, `~/.agents/skills`,
`~/.codex/skills`, `~/.dsh/skills` + project equivalents;
`--no-project` skips project dirs. Explicit paths scan only those.

## Commands

| Command / flag | Meaning |
|---|---|
| `triggercheck scan [paths...]` | Scan skill-set directories; auto-discover with no paths |
| `triggercheck check [paths...]` | Same verdicts, "check this set" framing |
| `--explain` | Reasons and boundary sentence per pair in text output (JSON always carries them) |
| `--json` / `--format json` | JSON report with reasons, confidence, suppressed |
| `--markdown` | Markdown report for issues/PRs |
| `--strict` | Suspect/format/danger/budget findings also exit 1 |
| `--budget-chars N` | Description set budget (default 20000 chars) |
| `--ignore FILE` | Suppression list, see below |
| `--rules FILE` | Alternate rule table; a bad file degrades to unclassified + warning, never a crash |
| `--inventory FILE` | Read skills from inventory JSON (`-` for stdin) instead of scanning |
| `--no-project` | Skip project-level dirs during auto-discovery |
| `--help` / `scan --help` / `--version` | Help and version |

Exit-code matrix:

| Situation | Exit code |
|---|---|
| No hard clash | 0 |
| Hard clash found | 1 |
| `--strict` with suspect/format/danger/budget findings | 1 |
| Missing path, missing ignore file, bad arguments | 2 |
| `--rules` file broken or missing | No crash: warning + classification disabled, code follows the rest |

Also checks: duplicate-name shadowing, near-duplicate
descriptions, broken references (`references/…`, `scripts/…`),
description set budget and overlong singles, basic format,
dangerous-pattern hints (**not a security audit**).

## Reading the report

The header profiles the set first: total skills, classified count,
coverage. Low coverage (no frontmatter, underscore names) means
more suspects and weaker conclusions — unclassified skills are
listed by name, never silently guessed at.

Each pair carries both names, tier, reasons (shared trigger,
adjacent capabilities, polarity clash), confidence (high/low; low
means fallback input, capped at suspect), and a boundary-sentence
template. `suppressed by ignore: N` counts appealed pairs; they
are always counted, never silently dropped.

The budget section reports total description chars and a rough
token estimate: descriptions enter every session's context, so a
large set taxes every conversation. Singles over 1000 chars are
named individually.

## Configuration: editable / warned / locked

**Editable**: scan paths, `--budget-chars`, `--strict`, output
format, ignore lists, `--rules` alternate rule table (see
`src/triggercheck/rules.json`).

**Warned**: a broken `--rules` file prints a "classification
disabled" warning at the top of the report; ignored pairs are
counted; a tiny budget triggers over-budget findings. All allowed,
none silent.

**Locked** (design boundaries, no switch): read-only, offline;
suspect never upgrades to a hard verdict; fallback input (no
frontmatter) is capped at suspect; danger hints never pose as a
security audit; ignored pairs are always counted in the report.

## Appealing false positives (ignore)

```sh
# plain lines: name or a::b, # comments
echo "flight-booking::hotel-booking" > .triggercheck-ignore
triggercheck scan --ignore .triggercheck-ignore
# or JSON: {"skills": ["x"], "pairs": [["a", "b"]]}
```

Entries match **literally — no glob**: `hotel-*` does not suppress
`hotel-a` (a regression test pins this so docs and behavior cannot
drift apart silently).

Or inline in a SKILL.md: `<!-- triggercheck: ignore -->` (all
pairs for that skill) / `<!-- triggercheck: ignore-pair other -->`.

## How it decides

60 capability domains (EN+中文 trigger phrases, objects, polarity
pairs, verb classes) in `src/triggercheck/rules.json` — data, not
code. Generic capability domains are welcome contributions;
per-skill keywords are not. Bare meta words (skill/search/publish/
context) never classify alone; only the first 240 description
chars participate; body text never does; no frontmatter means
name+title fallback capped at suspect.

Pairwise verdicts weigh four things: same or adjacent capability,
overlapping objects, shared strong triggers, opposite polarity
(Chinese output vs English output). Same family with disjoint
artifacts (docx vs pptx) is compatible, listed so you can see what
was deliberately not flagged.

## Honest limits

- Small-sample validation: holdout hard 5/5, regression sets 4/4,
  suspect candidates ~60% (`evaluate.py`).
- Real scans (2026-12-19): a 59-skill directory without
  frontmatter — 92% coverage, 0 hard, 12 suspect, 2 compatible;
  three underscore-named custom skills — 0% coverage, stated
  plainly instead of guessed.
- Suspect false-alarm shapes, by class: intentionally separate
  adjacent capabilities, low-confidence no-frontmatter fallback,
  polysemy (home), generic suffixes (helper), unaligned synonym
  verbs (generate vs create).
- Known misses: keyword stuffing past the first 240 chars,
  unparsed polarity negation ("read-only, never edit"),
  capability domains outside the 60 in the rule table.
- Not a security scanner, installer/syncer, or registry; never
  modifies or disables skills.

## FAQ

**Does suspect mean the two skills conflict?** No. It is a
candidate list, ~60% real adjacencies on holdout. Read the
reasons; ignore pairs you confirm are fine.

**Why is my skill unclassified?** Usually: no frontmatter and a
title without capability words, underscore name plus long title,
or a domain outside the 60 rule domains. Add frontmatter
name/description and state the trigger scenario in the first
240 chars.

**Can it fix things automatically?** No, and it will not. The
report offers a boundary sentence; whether and how to edit is
your call.

**Does it upload my skills?** No. Read-only, offline, zero
dependencies, no network requests at all.

**Are danger hints a security audit?** No — a hint layer for
patterns like `curl | bash`. For real scanning use Cisco
skill-scanner or NVIDIA SkillSpector.

**Does ignore support wildcards?** No, literal matching only.
`hotel-*` does not suppress `hotel-a`.

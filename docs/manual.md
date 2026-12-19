# triggercheck manual

> 中文版：[manual.zh-CN.md](manual.zh-CN.md) · Overview: [../README.md](../README.md)

Check whether your installed agent skills fight over the same
prompts. Read-only, offline, zero dependencies; never uploads,
modifies, or disables a skill.

## The three tiers (read this first)

| Tier | Meaning | What to do |
|---|---|---|
| hard | Trustworthy: same capability + overlapping object + shared strong trigger / duplicate-name shadowing / polarity clash | Apply the boundary sentence from the report, or remove one |
| suspect | Candidate list, not a verdict (~60% real adjacencies on holdout) | Review `--explain` reasons; ignore pairs you confirm are fine |
| compatible | Same family, disjoint artifacts, deliberately not flagged | Nothing |

## How it triggers

| Mode | When | Notes |
|---|---|---|
| Manual CLI | You run the command | `triggercheck scan` |
| Agent-invoked | Installed as a skill; the agent runs it when you ask why a skill triggered wrongly or never triggers | Agent only reads the report; never edits skills without your approval |
| CI / scheduled | Your own pipeline | `--strict` makes suspect findings exit 1 too; no daemon, nothing scans until wired up |

## Install (current state, honestly)

Not on PyPI yet; install from source:

```sh
git clone <repo-url> && cd skill-triggercheck
pip install .            # or pipx install .
triggercheck --version
# or without installing:
python3 triggercheck.py scan
```

Python ≥ 3.10. PyYAML optional (used for frontmatter if present,
tolerant built-in parser otherwise).

## Per-product install & invocation

Rule-file products share the same `SKILL.md`; only the directory
and trigger differ:

| Product | Install | Invocation | Config |
|---|---|---|---|
| Generic CLI | `pip install .` | Manual `triggercheck scan [paths...]` | CLI flags / ignore file |
| Claude Code | Put repo `SKILL.md` in `~/.claude/skills/triggercheck/`; CLI on PATH or point SKILL.md at your checkout | Agent-invoked on trigger questions; manual CLI also works | `~/.claude/skills` auto-discovered |
| Codex | Same, in `~/.codex/skills/triggercheck/` (or project `.codex/skills/`) | Same | `~/.codex/skills` auto-discovered |
| DSH | Same, in `~/.dsh/skills/triggercheck/` | Same | `~/.dsh/skills` auto-discovered; shadowing rank order unverified, reported as risk only |
| Generic agents dir | Same, in `~/.agents/skills/triggercheck/` | Same | `~/.agents/skills` auto-discovered |

Auto-discovery: `~/.claude/skills`, `~/.agents/skills`,
`~/.codex/skills`, `~/.dsh/skills` + project equivalents;
`--no-project` skips project dirs. Explicit paths scan only those.

## Commands

```sh
triggercheck scan
triggercheck scan ~/.claude/skills ~/.dsh/skills --explain
triggercheck check ./my-skills --markdown
triggercheck scan --json > report.json
triggercheck check --inventory inventory.json   # or - for stdin
triggercheck scan --strict
triggercheck scan --budget-chars 30000
triggercheck scan --rules my-rules.json
triggercheck --help / scan --help / --version
```

Exit codes: `0` no hard clash; `1` hard clash (with `--strict`,
also suspect/format/danger/budget); `2` input/usage error.

Also checks: duplicate-name shadowing, near-duplicate
descriptions, broken references, description set budget, basic
format, dangerous-pattern hints (**not a security audit**).

## Configuration: editable vs locked

**Editable**: scan paths, `--budget-chars`, `--strict`, output
format, ignore lists, `--rules` alternate rule table (see
`src/triggercheck/rules.json`; a bad file degrades to
unclassified + warning, never a crash).

**Locked** (design boundaries, no switch): read-only, offline;
suspect never upgrades to a hard verdict; danger hints never pose
as a security audit; ignored pairs are always counted in the
report, never silently dropped.

## Appealing false positives (ignore)

```sh
echo "flight-booking::hotel-booking" > .triggercheck-ignore
triggercheck scan --ignore .triggercheck-ignore
# or JSON: {"skills": ["x"], "pairs": [["a", "b"]]}
```

Or inline in a SKILL.md: `<!-- triggercheck: ignore -->` /
`<!-- triggercheck: ignore-pair other-name -->`. The report shows
`suppressed by ignore: N`.

## How it decides, honest limits

60 capability domains (EN+中文 trigger phrases, objects, polarity
pairs, verb classes) in `src/triggercheck/rules.json` — data, not
code. Bare meta words never classify alone; only the first 240
description chars participate; no frontmatter means name+title
fallback capped at suspect.

- Small-sample validation: holdout hard 5/5, suspect ~60%
  (`evaluate.py`).
- Real-scan reference (2026-12-19): a 59-skill directory without
  frontmatter — 92% coverage, 0 hard, 12 suspect, mostly
  low-confidence fallback candidates; read the reasons first.
- Known miss/false-alarm modes: keyword stuffing, unaligned
  synonym verbs, generic suffixes, polysemy (home), unparsed
  polarity negation.
- Not a security scanner, installer/syncer, or registry; never
  modifies or disables skills.

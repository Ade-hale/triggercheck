---
name: triggercheck
description: Check whether installed agent skills fight over the same prompts. Use when the user asks why a skill triggered instead of another, why a skill never triggers, or wants an audit of their installed skill set for trigger collisions, shadowing, broken references, or description budget. Read-only and offline.
---

# triggercheck

Set-level trigger-collision check for installed agent skills.
Bundled with the triggercheck plugin/extension; the scanner is
`triggercheck.py` at the plugin root (two levels above this file),
zero dependencies, Python 3.10+.

## Run

```sh
# from the plugin root (the directory containing triggercheck.py)
python3 triggercheck.py scan --explain

# explicit roots
python3 triggercheck.py scan ~/.claude/skills ~/.dsh/skills --json
```

Auto-discovery covers `~/.claude/skills`, `~/.agents/skills`,
`~/.codex/skills`, `~/.gemini/skills`, `~/.dsh/skills` (honoring
`$DSH_HOME` / `$DSH_AGENTS_HOME`) and project-level dirs.
Exit codes: 0 = no hard clash, 1 = hard clash, 2 = input error.

## How to report results

- Start from the report's verdict line, then present each finding
  with its recommended action (keep which / remove which / split
  triggers / ignore line) — the report carries these bilingually.
- **hard** pairs are trustworthy: present them as real collisions.
- **suspect** pairs are a candidate list (~60% real on holdout), NOT
  verdicts: present them as "worth a look", never as conflicts.
- **compatible** pairs need no action.
- Also surface shadowing (same name, multiple roots), broken
  references, and description-budget overruns when present.
- Dangerous-pattern hints are not a security audit; recommend Cisco
  skill-scanner / NVIDIA SkillSpector for real scanning.
- Never modify or disable a skill based on this report without the
  user's explicit approval. Suppress known pairs via `--ignore` or
  `<!-- triggercheck: ignore-pair name -->` in the SKILL.md.

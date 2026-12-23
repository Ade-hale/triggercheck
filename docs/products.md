# triggercheck per-product install & invocation

> 中文版：[products.zh-CN.md](products.zh-CN.md) · Manual:
> [manual.md](manual.md)

One `SKILL.md` contract, different homes: directory, trigger, and
permission boundary differ per product. This page keeps them
straight so one product's install steps are never pasted onto
another.

## Current state, honestly

- **Not on PyPI yet**: source install (`pip install .` /
  `pipx install .`); `uvx triggercheck` does not work yet.
- **No per-product plugin packages**: Claude Code / Codex / DSH /
  Cursor all use the generic "drop in SKILL.md + CLI on PATH"
  route. There is no marketplace listing; do not install it with
  plugin commands.
- The tool is read-only and offline; "permissions" below means
  what it may do inside that product.

## Overview

| Product | Install | Invocation / trigger | Config | Permissions |
|---|---|---|---|---|
| Generic CLI | Source `pip install .` | Manual `triggercheck scan [paths...]` | CLI flags / ignore file | Read-only scan, modifies nothing |
| Claude Code | Repo `SKILL.md` into `~/.claude/skills/triggercheck/`; CLI on PATH (or point SKILL.md at your checkout) | Agent-invoked when you ask about trigger collisions; manual CLI also works | `~/.claude/skills` auto-discovered | Agent reads the report only; never edits skills without approval |
| Codex | Same, into `~/.codex/skills/triggercheck/` or project `.codex/skills/` | Same | `~/.codex/skills` auto-discovered | Same |
| Gemini CLI | Same, into `~/.gemini/skills/triggercheck/` or project `.gemini/skills/` (`.agents/skills/` alias wins within a tier) | Same | `~/.gemini/skills` auto-discovered | Same |
| DSH | Same, into `~/.dsh/skills/triggercheck/` | Same | `~/.dsh/skills` auto-discovered | Same; shadowing rank verified (below) |
| Cursor | SKILL.md contract into project rules (e.g. `.cursor/rules/`); CLI on PATH | Agent runs the CLI when you ask for an audit | Explicit paths; Cursor dirs are not auto-discovered | Read-only report |
| Generic agents dir | Into `~/.agents/skills/triggercheck/` | Same as Claude Code | `~/.agents/skills` auto-discovered | Read-only report |
| CI | Source-install in the pipeline, run the CLI | Every push/PR, per your own config | `--strict`, `--ignore`, `--json` | Exit-code gate, no repo writes |

## Per product

### Generic CLI

```sh
git clone https://github.com/Ade-hale/triggercheck
cd triggercheck && pip install .
triggercheck scan --explain
```

Trigger: manual. Config: CLI flags and the ignore file.
Uninstall: `pip uninstall triggercheck`.

### Claude Code

Copy the repo-root `SKILL.md` to
`~/.claude/skills/triggercheck/SKILL.md` and make sure the
`triggercheck` command is on PATH (or edit SKILL.md to call
`python3 /path/to/triggercheck.py`). Ask "why didn't this skill
trigger / why did the wrong one trigger" and the agent runs the
scan and reports in the three-tier framing. Disable by deleting
the directory.

### Codex

Same SKILL.md, different home: `~/.codex/skills/triggercheck/`
(global) or project `.codex/skills/triggercheck/` (travels with
the repo). Trigger and permissions as above.

### Gemini CLI

Home: `~/.gemini/skills/triggercheck/` (global) or project
`.gemini/skills/triggercheck/`; `.agents/skills/` is a same-tier
alias and takes precedence over `.gemini/skills/`.
`gemini skills install <git-url|dir>` also works. Trigger and
permissions as above.

### DSH

Home: `~/.dsh/skills/triggercheck/`. Same-name directory
priority (rank, lower wins) verified 2026-12-23 against the real
host source: project `.dsh/skills` (100) < project
`.agents/skills` (200) < custom dirs (300) < `~/.dsh/skills`
(400) < `~/.agents/skills` (500) < bundled (600). Reports name
the copy DSH would load. Trigger and permissions as above.

## Host verification status (2026-12-23)

| Host | Status | Evidence |
|---|---|---|
| Codex | Real discovery verified | Local codex-cli 0.164.0-alpha.9; `codex debug prompt-input` listed triggercheck installed in `~/.codex/skills`, plus project `.codex/skills` and `.agents/skills`; same-name copies both listed, no dedupe. Not logged in, model-side triggering unverified |
| DSH | Real model run verified | Host 0.3.0-rc.2 headless profile, isolated `DSH_HOME`: natural-language audit request (skill not named) → model loaded triggercheck from project `.dsh/skills`, ran the scan, reported 1 hard pair with keep/remove recommendation, modified nothing. Shadowing rank verified in host source; scan now honors `$DSH_HOME`/`$DSH_AGENTS_HOME` user roots. GUI triggering not separately verified |
| Claude Code | Real discovery verified | Official install script, Claude Code 2.1.357; debug log loaded triggercheck from project `.claude/skills` and user `~/.claude/skills`. Model triggering not verified |
| Gemini CLI | Real discovery verified | `@google/gemini-cli` 0.74.1 (earlier no-output binary was a full /tmp tmpfs corrupting the install); `gemini skills list --all` in a trusted workspace listed triggercheck + fixture skills from project `.gemini/skills`, user `~/.gemini/skills`, and `.agents/skills` alias won over `.gemini/skills` for a same-name skill. Model triggering unverified: needs `GEMINI_API_KEY` or Google sign-in |

### Cursor

Cursor directories are not auto-discovered: put the SKILL.md
contract into project rules and pass explicit paths, e.g.
`triggercheck scan ~/.cursor/skills --explain` (adjust to your
actual skills directory). Do not assume auto-discovery.

### Generic agents directory

Runtimes following the `~/.agents/skills` convention:
`~/.agents/skills/triggercheck/SKILL.md`, everything else as
Claude Code.

### CI

```yaml
- run: pip install git+https://github.com/Ade-hale/triggercheck
- run: triggercheck scan ./skills --strict --json > report.json
```

Exit codes: 0 no hard clash, 1 hard clash (`--strict` includes
suspect and friends), 2 input error. Read-only; needs no write
permission or token.

## Which setup when

| Situation | Setup |
|---|---|
| One-off audit of your own set | Generic CLI, manual scan |
| You keep asking the agent about triggers | That product's SKILL.md route |
| Team skill repo gate | CI + `--strict` + ignore list in the repo |
| One skill set shared across products | SKILL.md per product; scan all roots in one run so shadowing is reported too |

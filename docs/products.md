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
- **Plugin packages: Codex, DSH, QwenPaw** (one scanner, three
  adapters; see below). Claude Code / Cursor still use the generic
  "drop in SKILL.md + CLI on PATH" route.
- The tool is read-only and offline; "permissions" below means
  what it may do inside that product.

## Overview

| Product | Install | Invocation / trigger | Config | Permissions |
|---|---|---|---|---|
| Generic CLI | Source `pip install .` | Manual `triggercheck scan [paths...]` | CLI flags / ignore file | Read-only scan, modifies nothing |
| Claude Code | Repo `SKILL.md` into `~/.claude/skills/triggercheck/`; CLI on PATH (or point SKILL.md at your checkout) | Agent-invoked when you ask about trigger collisions; manual CLI also works | `~/.claude/skills` auto-discovered | Agent reads the report only; never edits skills without approval |
| Codex | Plugin: `codex plugin marketplace add Ade-hale/triggercheck` then `codex plugin add triggercheck@triggercheck` (or drop SKILL.md into `~/.codex/skills/triggercheck/`) | Same | Plugin cache / `~/.codex/skills` auto-discovered | Same |
| Gemini CLI | Same, into `~/.gemini/skills/triggercheck/` or project `.gemini/skills/` (`.agents/skills/` alias wins within a tier) | Same | `~/.gemini/skills` auto-discovered | Same |
| DSH | Plugin `dsh-triggercheck` (this repo root: `package.json` + `cordis.patch.yml`), or SKILL.md into `~/.dsh/skills/triggercheck/` | Agent tool `triggercheck_scan` / same | Profile bundles | Same; shadowing rank verified (below) |
| QwenPaw | Plugin in `plugins/qwenpaw/` (`plugin.json` + `main.py`, SDK tools capability) | Agent tool `triggercheck_scan` | `qwenpaw plugin install <dir>` | Same |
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

Plugin route (recommended): this repo carries
`.codex-plugin/plugin.json` plus a repo marketplace at
`.agents/plugins/marketplace.json`, so it installs as a plugin:

```sh
codex plugin marketplace add Ade-hale/triggercheck
codex plugin add triggercheck@triggercheck
```

The plugin bundles the `triggercheck` skill and the scanner
(`triggercheck.py`, zero dependencies); uninstall with
`codex plugin remove triggercheck@triggercheck`.

Skill-only route: same SKILL.md into
`~/.codex/skills/triggercheck/` (global) or project
`.codex/skills/triggercheck/` (travels with the repo).
Trigger and permissions as above.

### Gemini CLI

Home: `~/.gemini/skills/triggercheck/` (global) or project
`.gemini/skills/triggercheck/`; `.agents/skills/` is a same-tier
alias and takes precedence over `.gemini/skills/`.
`gemini skills install <git-url|dir>` also works. Trigger and
permissions as above.

### DSH

Plugin route: this repo root is the `dsh-triggercheck` package
(`package.json` `dsh.bundle.patch` + `cordis.patch.yml` +
`index.js` registering the read-only `triggercheck_scan` tool).
Add it to your profile bundles (dependency + bundle entry), the
same way as other DSH plugins. Skill-only route:
`~/.dsh/skills/triggercheck/`. Same-name directory
priority (rank, lower wins) verified 2026-12-23 against the real
host source: project `.dsh/skills` (100) < project
`.agents/skills` (200) < custom dirs (300) < `~/.dsh/skills`
(400) < `~/.agents/skills` (500) < bundled (600). Reports name
the copy DSH would load. Trigger and permissions as above.

## Host verification status (2026-12-23)

| Host | Status | Evidence |
|---|---|---|
| Codex | Real discovery verified | Local codex-cli 0.164.0-alpha.9; `codex debug prompt-input` listed triggercheck installed in `~/.codex/skills`, plus project `.codex/skills` and `.agents/skills`; same-name copies both listed, no dedupe. Model triggering verified 2026-12-23 (natural-language audit request, skill not named); plugin install + discovery verified same day (`codex plugin add triggercheck@triggercheck`, skill listed as `triggercheck:triggercheck`) |
| DSH | Real model run verified | Host 0.3.0-rc.2 headless profile, isolated `DSH_HOME`: natural-language audit request (skill not named) → model loaded triggercheck from project `.dsh/skills`, ran the scan, reported 1 hard pair with keep/remove recommendation, modified nothing. Shadowing rank verified in host source; scan now honors `$DSH_HOME`/`$DSH_AGENTS_HOME` user roots. GUI triggering not separately verified |
| Claude Code | Real discovery verified | Official install script, Claude Code 2.1.357; debug log loaded triggercheck from project `.claude/skills` and user `~/.claude/skills`. Model triggering not verified |
| Gemini CLI | Real discovery verified | `@google/gemini-cli` 0.74.1 (earlier no-output binary was a full /tmp tmpfs corrupting the install); `gemini skills list --all` in a trusted workspace listed triggercheck + fixture skills from project `.gemini/skills`, user `~/.gemini/skills`, and `.agents/skills` alias won over `.gemini/skills` for a same-name skill. Model triggering verified 2026-12-23 with an API key (natural-language audit request, skill not named) |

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

### QwenPaw

Plugin in `plugins/qwenpaw/` (public `qwenpaw.plugins` SDK,
`tools` capability, one `triggercheck_scan` tool). Local install:

```sh
python3 plugins/qwenpaw/package.py   # self-contained zip in dist/
# or install the directory directly:
qwenpaw plugin install plugins/qwenpaw
```

Verified 2026-12-23 against QwenPaw 2.3.1: official checker
`python -m qwenpaw.plugins.check plugins/qwenpaw --runtime`
passes (compatible), directory install lists `triggercheck
v0.1.0`. Publishing to AgentScope Platform
(platform.agentscope.io/plugins/) is a separate step.

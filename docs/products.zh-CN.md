# triggercheck 分产品安装与调用对照

> English: [products.md](products.md) · 手册：[manual.zh-CN.md](manual.zh-CN.md)

同一份 `SKILL.md` 契约，不同产品放的目录、触发方式、权限边界
不同。这份对照把它们分清楚，避免把 A 产品的装法套到 B 产品上。

## 现状声明（如实标注）

- **PyPI 未发布**：现阶段源码安装（`pip install .` / `pipx
  install .`），`uvx triggercheck` 还用不了。
- **插件包：Codex、DSH、QwenPaw**（一份扫描器，三套适配层，
  见下）。Claude Code/Cursor 仍是「放 SKILL.md + CLI 在
  PATH」的通用接法。
- 工具本身只读离线；下表「权限」指它在该产品里能做什么。

## 总对照表

| 产品 | 安装方式 | 调用/触发 | 配置位置 | 权限边界 |
|---|---|---|---|---|
| 通用 CLI | 源码 `pip install .` | 手动 `triggercheck scan [路径...]` | 命令行参数 / ignore 文件 | 只读扫描，不改任何文件 |
| Claude Code | 仓库 `SKILL.md` 放 `~/.claude/skills/triggercheck/`，CLI 在 PATH（或改 SKILL.md 命令为 checkout 路径） | 用户问触发冲突时 agent 自动调用；也可手动 CLI | `~/.claude/skills` 自动发现 | agent 只读报告，未经批准不改 skill |
| Codex | 插件：`codex plugin marketplace add Ade-hale/triggercheck` 后 `codex plugin add triggercheck@triggercheck`（或 SKILL.md 放 `~/.codex/skills/triggercheck/`） | 同上 | 插件缓存 / `~/.codex/skills` 自动发现 | 同上 |
| Gemini CLI | 同上放 `~/.gemini/skills/triggercheck/` 或项目 `.gemini/skills/`（`.agents/skills/` 别名同级优先） | 同上 | `~/.gemini/skills` 自动发现 | 同上 |
| DSH | 插件 `dsh-triggercheck`（仓库根 `package.json` + `cordis.patch.yml`），或 SKILL.md 放 `~/.dsh/skills/triggercheck/` | agent 工具 `triggercheck_scan` / 同上 | profile bundles | 同上；同名遮蔽 rank 已核实（见下） |
| QwenPaw | 插件在 `plugins/qwenpaw/`（`plugin.json` + `main.py`，SDK tools 能力） | agent 工具 `triggercheck_scan` | `qwenpaw plugin install <目录>` | 同上 |
| Cursor | 仓库 `SKILL.md` 内容放入项目规则（如 `.cursor/rules/`），CLI 在 PATH | 对话里要求审计时 agent 调用 CLI | 显式传路径扫描，Cursor 目录不在自动发现内 | 只读报告 |
| 通用 agents 目录 | 放 `~/.agents/skills/triggercheck/` | 同 Claude Code | `~/.agents/skills` 自动发现 | 只读报告 |
| CI | 流水线里源码安装后跑 CLI | 每次提交/PR 自动（你自己的配置） | `--strict`、`--ignore`、`--json` | 退出码把关，不写仓库 |

## 逐产品说明

### 通用 CLI

```sh
git clone https://github.com/Ade-hale/triggercheck
cd triggercheck && pip install .
triggercheck scan --explain
```

触发：手动。配置：命令行参数与 ignore 文件。卸载：
`pip uninstall triggercheck`。

### Claude Code

把仓库根目录 `SKILL.md` 复制到
`~/.claude/skills/triggercheck/SKILL.md`，并保证
`triggercheck` 命令在 PATH（或把 SKILL.md 里的命令改成
checkout 路径 `python3 /path/to/triggercheck.py`）。之后问
「为什么这个技能没触发/触发错了」时 agent 会自动跑扫描并
按三级口径汇报。停用：删掉该目录。

### Codex

插件装法（推荐）：本仓库带 `.codex-plugin/plugin.json` 与
仓库 marketplace `.agents/plugins/marketplace.json`，可直接
按插件安装：

```sh
codex plugin marketplace add Ade-hale/triggercheck
codex plugin add triggercheck@triggercheck
```

插件内含 triggercheck 技能与扫描器（`triggercheck.py`，
零依赖）；卸载：`codex plugin remove triggercheck@triggercheck`。

只装技能：同一份 SKILL.md 放 `~/.codex/skills/triggercheck/`
（全局）或项目内 `.codex/skills/triggercheck/`（随仓库走）。
触发与权限同上。

### Gemini CLI

目录 `~/.gemini/skills/triggercheck/`（全局）或项目内
`.gemini/skills/triggercheck/`；`.agents/skills/` 是同级
别名且优先于 `.gemini/skills/`。也可
`gemini skills install <git-url|目录>` 安装。触发与权限同上。

### DSH

插件装法：仓库根即 `dsh-triggercheck` 包（`package.json` 的
`dsh.bundle.patch` + `cordis.patch.yml` + `index.js` 注册只读
工具 `triggercheck_scan`），按其他 DSH 插件一样加进 profile
bundles（依赖 + bundle 条目）。只装技能：目录
`~/.dsh/skills/triggercheck/`。同名遮蔽的目录优先级
（rank，越小越优先）已于 2026-12-23 对照真实宿主源码核实：
项目 `.dsh/skills`（100）< 项目 `.agents/skills`（200）<
自定义目录（300）< `~/.dsh/skills`（400）<
`~/.agents/skills`（500）< 内置（600）。报告会指出 DSH 里
哪一份生效。触发与权限同上。

## 实机验证状态（2026-12-23）

| 宿主 | 状态 | 证据 |
|---|---|---|
| Codex | 真机发现跑通 | 本机 codex-cli 0.164.0-alpha.9，`codex debug prompt-input` 真实列出装入 `~/.codex/skills` 的 triggercheck；项目 `.codex/skills` 与 `.agents/skills` 亦发现，同名两份都列出不去重。模型触发已于 2026-12-23 验证（自然语言审计请求、未点名技能）；插件安装与发现同日验证（`codex plugin add triggercheck@triggercheck`，技能以 `triggercheck:triggercheck` 列出） |
| DSH | 真机模型跑通 | 宿主 0.3.0-rc.2 headless profile、隔离 `DSH_HOME`：自然语言审计请求（未点名技能）→ 模型从项目 `.dsh/skills` 加载 triggercheck、跑扫描、报 1 组硬冲突与保留/删除建议，未改文件。遮蔽 rank 源码核实；扫描已认 `$DSH_HOME`/`$DSH_AGENTS_HOME` 用户根。GUI 触发未单独验 |
| Claude Code | 真机发现跑通 | 官方脚本装上 2.1.357；debug 日志确认从项目 `.claude/skills` 与用户 `~/.claude/skills` 加载 triggercheck。模型触发未验证 |
| Gemini CLI | 真机发现跑通 | `@google/gemini-cli` 0.74.1（此前二进制无输出是 /tmp tmpfs 满损坏安装）；可信工作区 `gemini skills list --all` 列出项目 `.gemini/skills` 的 triggercheck 与 fixture、用户 `~/.gemini/skills`，同名时 `.agents/skills` 别名优先。模型触发已于 2026-12-23 用 API key 验证（自然语言审计请求、未点名技能） |

### Cursor

Cursor 不在自动发现目录内：把 SKILL.md 的契约内容放进项目
规则，扫描时显式传路径，例如
`triggercheck scan ~/.cursor/skills --explain`（按你的实际
技能目录调整）。不要假设它会自动发现。

### 通用 agents 目录

支持 `~/.agents/skills` 约定的运行时：放
`~/.agents/skills/triggercheck/SKILL.md`，其余同 Claude Code。

### CI

```yaml
- run: pip install git+https://github.com/Ade-hale/triggercheck
- run: triggercheck scan ./skills --strict --json > report.json
```

退出码：0 无硬冲突、1 有硬冲突（`--strict` 含疑似等）、
2 输入错误。只读，不需要写权限或 token。

## 选择指南

| 场景 | 装法 |
|---|---|
| 就想查一次自己装了什么 | 通用 CLI 手动扫 |
| 经常在 agent 里问触发问题 | 对应产品的 SKILL.md 接法 |
| 团队技能仓库把关 | CI + `--strict` + ignore 清单入库 |
| 多个产品共用一套技能 | 各产品各放一份 SKILL.md，扫描时多路径一起传，同名遮蔽一并报 |

### QwenPaw

插件在 `plugins/qwenpaw/`（公开 `qwenpaw.plugins` SDK，
`tools` 能力，一个 `triggercheck_scan` 工具）。本地安装：

```sh
python3 plugins/qwenpaw/package.py   # 自包含 zip 在 dist/
# 或直接装目录：
qwenpaw plugin install plugins/qwenpaw
```

2026-12-23 对 QwenPaw 2.3.1 验证：官方 checker
`python -m qwenpaw.plugins.check plugins/qwenpaw --runtime`
通过（compatible），目录安装后列表显示 `triggercheck
v0.1.0`。发布到 AgentScope Platform
（platform.agentscope.io/plugins/）是单独一步。

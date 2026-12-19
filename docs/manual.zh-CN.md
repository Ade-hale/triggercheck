# triggercheck 使用手册

> English: [manual.md](manual.md) · 概览：[../README.zh-CN.md](../README.zh-CN.md)

查你已安装的 agent skills 之间会不会抢同一句触发语。只读、离线、
零依赖，不上传、不修改、不禁用任何 skill。

## 报告三级（先读这个）

| 级别 | 含义 | 怎么处理 |
|---|---|---|
| 硬冲突 hard | 可信：同能力+对象重叠+共享强触发 / 同名遮蔽 / 极性对立 | 按报告里的边界句改 description，或卸载其一 |
| 疑似 suspect | 候选清单，不是结论（留出集约 60% 为真相邻） | 逐条看 `--explain` 依据，确认无事就 ignore 申诉 |
| 兼容 compatible | 同族但产物不同，故意不报 | 无需处理 |

## 触发方式

| 方式 | 触发时机 | 说明 |
|---|---|---|
| 手动 CLI | 你敲命令时 | `triggercheck scan`，最常用 |
| Agent 自动 | 装为 skill 后，用户问「为什么触发错/不触发」时 agent 调用 | 见下方分产品说明；agent 只读报告，未经你批准不改 skill |
| CI / 定时 | 你自己加的流水线 | `--strict` 让疑似也使退出码为 1；本工具无守护进程，未接入不自动扫 |

## 安装（当前状态如实标注）

PyPI 尚未发布，现阶段从源码装：

```sh
git clone <仓库地址> && cd skill-triggercheck
pip install .            # 或 pipx install .
triggercheck --version
# 不安装直接跑：
python3 triggercheck.py scan
```

要求 Python ≥ 3.10。PyYAML 可选（装了用它解析 frontmatter，
没装用内置容错解析）。

## 分产品安装与调用

规则文件型产品共用同一份 `SKILL.md`，区别在放哪个目录、谁来触发：

| 产品 | 安装 | 调用/触发 | 配置位置 |
|---|---|---|---|
| 通用 CLI | `pip install .` | 手动 `triggercheck scan [路径...]` | 命令行参数 / ignore 文件 |
| Claude Code | 把仓库 `SKILL.md` 放进 `~/.claude/skills/triggercheck/`，CLI 需在 PATH 或改 SKILL.md 里命令为 checkout 路径 | 对话里问触发冲突时 agent 自动调用；也可手动敲 CLI | `~/.claude/skills` 自动发现 |
| Codex | 同上放 `~/.codex/skills/triggercheck/`（或项目 `.codex/skills/`） | 同上 | `~/.codex/skills` 自动发现 |
| DSH | 放 `~/.dsh/skills/triggercheck/` | 同上 | `~/.dsh/skills` 自动发现；同名遮蔽的 rank 顺序未核实，报告只报风险 |
| 通用 agents 目录 | 放 `~/.agents/skills/triggercheck/` | 同上 | `~/.agents/skills` 自动发现 |

自动发现顺序：`~/.claude/skills`、`~/.agents/skills`、
`~/.codex/skills`、`~/.dsh/skills` + 当前项目对应目录；
`--no-project` 跳过项目级。显式传路径则只扫传的。

## 命令详解

```sh
triggercheck scan                     # 自动发现
triggercheck scan ~/.claude/skills ~/.dsh/skills --explain
triggercheck check ./my-skills --markdown
triggercheck scan --json > report.json
triggercheck check --inventory inventory.json   # 或 - 读 stdin
triggercheck scan --strict            # 疑似/格式/危险提示/超预算也 exit 1
triggercheck scan --budget-chars 30000
triggercheck scan --rules my-rules.json
triggercheck --help / scan --help / --version
```

退出码：`0` 无硬冲突；`1` 有硬冲突（`--strict` 时含疑似等）；
`2` 输入/用法错误。

还查：同名遮蔽、近重复 description、失效引用
（`references/…` 等不存在路径）、description 集合预算、
基础格式、危险模式提示（**不是安全审计**）。

## 配置：可改 / 锁定

**自由改**：扫描路径、`--budget-chars`、`--strict`、输出格式、
ignore 清单、`--rules` 换整份规则表（格式见
`src/triggercheck/rules.json`，坏文件降级为未分类+警告，不崩溃）。

**锁定不可改**（设计边界，无开关）：只读不改 skill；离线不上传；
疑似档永不升级为硬冲突结论；危险提示永不冒充安全审计；
被 ignore 抑制的对子必须在报告计数，不静默消失。

## 误报申诉（ignore）

确认某对没问题后抑制它，报告会显示 `suppressed by ignore: N`：

```sh
# ignore 文件：纯文本行 name 或 a::b，# 注释
echo "flight-booking::hotel-booking" > .triggercheck-ignore
triggercheck scan --ignore .triggercheck-ignore
# 或 JSON: {"skills": ["x"], "pairs": [["a", "b"]]}
```

或写进某个 SKILL.md 正文：
`<!-- triggercheck: ignore -->`（该 skill 全部对子）/
`<!-- triggercheck: ignore-pair 对方名 -->`。

## 判定方式与诚实边界

规则表 60 个能力域（中英触发短语、对象、极性对、动词类）在
`src/triggercheck/rules.json`，是数据不是代码。元词
（skill/search/publish）单独不构成分类；description 只取前
240 字，正文不参与；无 frontmatter 时 name+标题降级、封顶疑似。

- 验证样本小：留出集硬档 5/5、疑似候选约 60%（`evaluate.py`）。
- 真实扫描参考（2026-12-19）：59 个 skill 的目录（无
  frontmatter）覆盖率 92%、硬 0、疑似 12——疑似多为低置信
  降级产物，逐条看依据再决定。
- 已知漏检/误报：塞词、同义动词未对齐、helper 类后缀、
  一词多义（home）、极性否定未解析。
- 不做安全扫描、安装同步、注册表；永不修改或禁用 skill。

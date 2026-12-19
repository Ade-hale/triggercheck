# triggercheck 使用手册

> English: [manual.md](manual.md) · 概览：[../README.zh-CN.md](../README.zh-CN.md) ·
> 分产品安装：[products.zh-CN.md](products.zh-CN.md)

查你已安装的 agent skills 之间会不会抢同一句触发语。只读、离线、
零依赖，不上传、不修改、不禁用任何 skill。技能越装越多，别让它们
抢同一句话。

## 目录

- [报告三级（先读这个）](#报告三级先读这个)
- [触发方式](#触发方式)
- [安装](#安装当前状态如实标注)
- [快速开始](#快速开始)
- [命令详解](#命令详解)
- [报告解读](#报告解读)
- [配置：可改 / 改了提醒 / 锁定](#配置可改--改了提醒--锁定)
- [误报申诉（ignore）](#误报申诉ignore)
- [判定方式](#判定方式)
- [诚实边界](#诚实边界)
- [常见问题](#常见问题)

## 报告三级（先读这个）

| 级别 | 含义 | 怎么处理 |
|---|---|---|
| 硬冲突 hard | 可信：同能力+对象重叠+共享强触发 / 同名遮蔽 / 极性对立 | 按报告里的边界句改 description，或卸载其一 |
| 疑似 suspect | 候选清单，不是结论（留出集约 60% 为真相邻） | 逐条看 `--explain` 依据，确认无事就 ignore 申诉 |
| 兼容 compatible | 同族但产物不同，故意不报 | 无需处理 |

硬冲突是行动信号，疑似只是「值得看一眼」。把疑似当冲突去删
技能，是最常见的误用。

## 触发方式

| 方式 | 触发时机 | 说明 |
|---|---|---|
| 手动 CLI | 你敲命令时 | `triggercheck scan`，最常用 |
| Agent 自动 | 装为 skill 后，用户问「为什么触发错/不触发」时 agent 调用 | agent 只读报告，未经你批准不改 skill |
| CI / 定时 | 你自己加的流水线 | `--strict` 让疑似也使退出码为 1 |

没有守护进程，未接入不自动扫；所有对外动作（改 description、
卸载）都由人确认，工具本身永不执行。

## 安装（当前状态如实标注）

PyPI 尚未发布，现阶段从源码装：

```sh
git clone https://github.com/Ade-hale/triggercheck
cd triggercheck
pip install .            # 或 pipx install .
triggercheck --version
# 不安装直接跑：
python3 triggercheck.py scan
```

要求 Python ≥ 3.10。PyYAML 可选（装了用它解析 frontmatter，
没装用内置容错解析）。分产品安装位置与调用区别见
[products.zh-CN.md](products.zh-CN.md)。

## 快速开始

```sh
triggercheck scan                 # 自动发现全部已知目录
triggercheck scan --explain       # 每条判定带依据与边界句
triggercheck scan ~/.claude/skills ~/.dsh/skills
triggercheck check ./my-skills --markdown
triggercheck scan --json > report.json
```

自动发现顺序：`~/.claude/skills`、`~/.agents/skills`、
`~/.codex/skills`、`~/.dsh/skills` + 当前项目对应目录；
`--no-project` 跳过项目级。显式传路径则只扫传的。

## 命令详解

| 命令/参数 | 说明 |
|---|---|
| `triggercheck scan [路径...]` | 扫描目录集合；无路径时自动发现 |
| `triggercheck check [路径...]` | 与 scan 相同判定，语义上偏「检查这一组」 |
| `--explain` | 文本报告附每条判定的依据与边界句（JSON 恒带） |
| `--json` / `--format json` | JSON 报告，含 reasons、confidence、suppressed |
| `--markdown` | Markdown 报告，适合贴 issue/PR |
| `--strict` | 疑似/格式/危险提示/超预算也使退出码为 1 |
| `--budget-chars N` | description 集合预算（默认 20000 字符） |
| `--ignore FILE` | 抑制清单，见下 |
| `--rules FILE` | 换整份规则表；坏文件降级为未分类+警告，不崩溃 |
| `--inventory FILE` | 从清单 JSON 读技能（`-` 读 stdin），不扫目录 |
| `--no-project` | 自动发现时跳过项目级目录 |
| `--help` / `scan --help` / `--version` | 帮助与版本 |

退出码矩阵：

| 场景 | 退出码 |
|---|---|
| 无硬冲突 | 0 |
| 有硬冲突 | 1 |
| `--strict` 且有疑似/格式/危险提示/超预算 | 1 |
| 路径不存在、ignore 文件不存在、参数错误 | 2 |
| `--rules` 文件损坏或缺失 | 不崩溃：警告 + 分类禁用，退出码按其余结果 |

还查：同名遮蔽、近重复 description、失效引用
（`references/…`、`scripts/…` 等不存在路径）、description
集合预算与单个过长、基础格式、危险模式提示（**不是安全审计**）。

## 报告解读

报告头部先给集合画像：技能总数、已分类数与覆盖率。覆盖率低
（如无 frontmatter、下划线命名）时，疑似档会偏多、结论要打折
看——工具会把未分类技能逐个列出，不假装看懂。

每条对子包含：双方名字、级别、依据（共享触发词、相邻能力、
极性对立等）、置信度（high/low，low 即降级输入，封顶疑似）、
边界句模板。`suppressed by ignore: N` 表示被申诉抑制的对子数，
永远计数、永不静默消失。

集合预算段给出 description 总字符与粗估 token：描述会进每轮
上下文，集合越大税越重；单个 description 过长（>1000 字符）
单独点名。

## 配置：可改 / 改了提醒 / 锁定

**自由改**：扫描路径、`--budget-chars`、`--strict`、输出格式、
ignore 清单、`--rules` 换整份规则表（格式见
`src/triggercheck/rules.json`）。

**改了会提醒**：`--rules` 指向坏文件时报告顶部警告「分类已
禁用」；ignore 抑制了对子时报告计数；预算调得极低会触发超
预算提示。这些都允许，但不会悄悄发生。

**锁定不可改**（设计边界，无开关）：只读不改 skill；离线不
上传；疑似档永不升级为硬冲突结论；降级输入（无 frontmatter）
封顶疑似；危险提示永不冒充安全审计；被 ignore 抑制的对子
必须在报告计数。

## 误报申诉（ignore）

确认某对没问题后抑制它，报告会显示 `suppressed by ignore: N`：

```sh
# ignore 文件：纯文本行 name 或 a::b，# 注释
echo "flight-booking::hotel-booking" > .triggercheck-ignore
triggercheck scan --ignore .triggercheck-ignore
# 或 JSON: {"skills": ["x"], "pairs": [["a", "b"]]}
```

条目是**字面匹配，没有通配**：`hotel-*` 不会抑制 `hotel-a`
（有回归测试钉住这一行为，文档与实现不会悄悄漂移）。

或写进某个 SKILL.md 正文：
`<!-- triggercheck: ignore -->`（该 skill 全部对子）/
`<!-- triggercheck: ignore-pair 对方名 -->`。

## 判定方式

规则表 60 个能力域（中英触发短语、对象、极性对、动词类）在
`src/triggercheck/rules.json`，是数据不是代码；欢迎贡献通用
能力域，不接受给单个 skill 加专属词。元词（skill/search/
publish/context）单独不构成分类；description 只取前 240 字，
正文不参与；无 frontmatter 时 name+标题降级、封顶疑似。

两两判定看四件事：能力域是否相同或相邻、对象是否重叠、是否
共享强触发词、极性是否对立（如中文输出 vs 英文输出）。同族
但产物不同（docx vs pptx）判兼容并列出，让你看到什么被故意
没报。

## 诚实边界

- 验证样本小：留出集 28 个硬档 5/5、回归集 4/4、疑似候选
  约 60%（`evaluate.py`）。
- 真实扫描（2026-12-19）：59 个 skill 的目录（无 frontmatter）
  覆盖率 92%、硬 0、疑似 12、兼容 2；下划线命名+英文长标题
  的 3 个自定义技能覆盖率 0%，明说不猜。
- 疑似误报形态逐类：有意分开的相邻能力、无 frontmatter 低
  置信降级、一词多义（home 家居/房产）、helper 类通用后缀、
  同义动词未对齐（generate vs create）。
- 已知漏检：description 前 240 字之后塞词、极性否定
  （read-only, never edit）未解析、规则表外的新能力域。
- 不做安全扫描、安装同步、注册表；永不修改或禁用 skill。

## 常见问题

**疑似是不是说明两个技能冲突？** 不是。疑似是候选清单，
留出集约 60% 为真相邻；逐条看依据，确认无事就 ignore。

**为什么我的技能未分类？** 常见原因：无 frontmatter 且标题
不含能力词、下划线命名加长标题、能力域不在 60 个规则域内。
补 frontmatter 的 name/description，前 240 字写清触发场景。

**能自动修复吗？** 不能，也不会。报告给边界句模板，改不改、
怎么改由你决定。

**会上传我的技能内容吗？** 不会。只读、离线、零依赖，
不发任何网络请求。

**危险提示等于安全审计吗？** 不等于，只是 `curl | bash`
一类模式的提示层。真扫描请用 Cisco skill-scanner 或
NVIDIA SkillSpector。

**ignore 支持通配符吗？** 不支持，字面匹配。`hotel-*`
不会抑制 `hotel-a`。

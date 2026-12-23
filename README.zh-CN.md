<p align="center">
  <img src="assets/banner.svg" alt="triggercheck — 技能越装越多，别让它们抢同一句话" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Ade-hale/triggercheck/actions/workflows/test.yml"><img src="https://github.com/Ade-hale/triggercheck/actions/workflows/test.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-%E2%89%A53.10-blue" alt="Python ≥ 3.10">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License: MIT">
  <img src="https://img.shields.io/badge/dependencies-zero-brightgreen" alt="Zero dependencies">
</p>

<p align="center"><a href="README.md">English</a> · 中文</p>

**triggercheck** 查你已经装好的 agent skills 之间，会不会抢同一句
触发语。

技能是悄悄攒起来的。一个订机票、一个订酒店、第三个订「旅行」——
某天你说订酒店，回答你的却是机票技能；或者两个 description 宣称
同一句话，运行时挑错了，干脆没人应答。多数 skill 工具逐个给
skill 打分（格式/质量/安全），或帮你装更多；triggercheck 看的是
**集合**：宣称同一触发的对子、看着像其实产物不同可共存的对子
（docx vs pptx）、跨目录同名遮蔽、失效引用，以及整个集合每轮
会话都要交的 description 预算税。

只读、离线、零依赖（装了 PyYAML 会用，没有也不需要）。不上传、
不修改、不禁用任何 skill。

> 📌 状态：v0.1.0，现阶段源码安装，尚未上 PyPI。
> 📖 文档：[使用手册](docs/manual.zh-CN.md) ·
> [分产品安装与调用](docs/products.zh-CN.md)

## 🎯 报告最重要的一件事

三级判定含义完全不同：

| 级别 | 含义 | 怎么处理 |
|---|---|---|
| **硬冲突 hard** | 可信：同能力 + 对象重叠 + 共享强触发，或同名遮蔽，或同能力内极性对立 | 按报告里的边界句改 description，或卸载其一 |
| **疑似 suspect** | 候选清单，不是结论：相邻能力、一方对象未知、低置信输入 | 看 `--explain` 依据；确认无事就 ignore 申诉 |
| **兼容 compatible** | 同族但产物不同，故意不报 | 无需处理 |

冻结留出集上硬档精确率 5/5，疑似候选约 60% 是真相邻（样本小，
见「诚实边界」）。硬冲突是行动信号，疑似只是「值得看一眼」。

报告开头先给结论（有冲突 / 疑似待确认 / 无冲突），每条发现——
硬冲突、疑似、遮蔽、近重复、格式、失效引用——都带中英推荐操作：
保留哪份（附依据）、删或改名哪份、怎么拆触发词、ignore 行怎么写。
DSH 遮蔽会指出 rank 生效份；不同宿主的同名副本（如 DSH 与
Gemini）只提示同步防漂移，不会让你盲删。判定依据看 `--explain`
（JSON 恒带），另附可粘贴进 description 的边界句。

## 🔍 判定方式

```mermaid
flowchart LR
    A["🧩 已安装技能<br/>Claude / Codex / DSH / agents"] --> B["🔎 发现<br/>frontmatter，降级 name+标题"]
    B --> C["🏷️ 分类<br/>60 能力域、对象、极性"]
    C --> D{"⚖️ 两两判定"}
    D -->|"硬冲突"| E["🔴 改边界句<br/>或卸载其一"]
    D -->|"疑似"| F["🟡 候选清单<br/>看依据，无事 ignore"]
    D -->|"兼容"| G["🟢 可共存<br/>产物不同"]
```

规则表（60 个能力域、对象、极性对、动词类、中英触发短语）在
`src/triggercheck/rules.json`，是数据不是代码；欢迎贡献通用能力
域，不接受给单个 skill 加专属词。元词（skill/search/publish/
context）单独出现不构成分类；description 只取前 240 字，正文不
参与；无 frontmatter 时 name+标题降级、封顶疑似——降级输入永远
产生不了硬冲突结论。

## 🚀 快速开始

```sh
git clone https://github.com/Ade-hale/triggercheck
cd triggercheck
pip install .            # 或 pipx install .
triggercheck scan        # 自动发现 ~/.claude/skills、
                         # ~/.agents/skills、~/.codex/skills、
                         # ~/.dsh/skills + 项目级目录

triggercheck scan ~/.claude/skills ~/.dsh/skills --explain
triggercheck check ./my-skills --markdown
triggercheck scan --json > report.json
triggercheck check --inventory inventory.json
python3 triggercheck.py scan   # 不安装，checkout 里直接跑
```

退出码：`0` 无硬冲突，`1` 有硬冲突（`--strict` 时疑似/格式/危险
提示/超预算也算），`2` 输入错误。

抑制已知对子：`--ignore FILE`（JSON
`{"skills": [...], "pairs": [["a", "b"]]}` 或纯文本行 `name` /
`a::b`，字面匹配、无通配），或在 SKILL.md 里写
`<!-- triggercheck: ignore -->` /
`<!-- triggercheck: ignore-pair 对方名 -->`。被抑制的对子会在
报告里计数，不会静默消失。

## 🧪 还查什么

- **同名遮蔽**：多个根目录有同名 skill。运行时加载哪个取决于其
  目录优先级（DSH rank 顺序待核实），只报风险不报赢家。
- **近重复**：不同名但 description 近乎相同。
- **失效引用**：`references/…`、`scripts/…` 等不存在的路径。
- **集合预算**：description 总字符 + 粗估 token（描述会进上下文，
  集合太大会税每一轮会话），单个过长也报。`--budget-chars N`。
- **基础格式**：frontmatter 缺 name/description、名字非小写连字符
  （仅警告，有些运行时允许更多）。
- **危险模式提示**：`curl … | bash` 之类。只是提示层，**不是安全
  审计**——真扫描请用 Cisco skill-scanner / NVIDIA SkillSpector。

## 📊 真实扫描

2026-12-19 只读实测，真实已安装集合：

| 集合 | 技能数 | 已分类 | 硬冲突 | 疑似 | 兼容 |
|---|---|---|---|---|---|
| 大型真实集（无 frontmatter，name+标题降级） | 59 | 54（92%） | 0 | 12 | 2 |
| 自定义技能（下划线命名、英文长标题） | 3 | 0（0%） | 0 | 0 | 0 |
| 单个 PR 预检技能 | 1 | 0 | 0 | 0 | 0 |

大型集的 12 条疑似多为低置信降级产物——订票相邻（体验 vs
航班）、财务对、健身对，正是这一档存在的意义：值得看一眼。
0% 的两行是诚实的漏检：下划线命名加长标题分类不到，工具明说，
不猜。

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

## 🛡️ 诚实边界

- 验证样本小：留出集 28 个硬档 5/5，回归集 4/4；疑似候选精确率
  留出集约 60%。数字与标注见 `evaluate.py`。
- 疑似误报形态逐类：有意分开的相邻能力（机票 vs 酒店）、无
  frontmatter 低置信降级、一词多义（home 家居/房产）、helper 类
  通用后缀、同义动词未对齐（generate vs create）。
- 已知漏检：description 前 240 字之后塞词、下划线命名加长标题
  （上表 0%）、极性否定（read-only, never edit）未解析。
- 不做安全扫描、安装同步、注册表；永不修改或禁用 skill。

## 🛠️ 开发

```sh
python3 -m unittest discover tests   # 61 测试：边界、真实形态、
                                     # 骨架、回归
python3 evaluate.py                  # A/B/C 回归 + 留出集 D
```

MIT。

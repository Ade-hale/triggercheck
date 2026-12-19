# triggercheck

> 硬冲突可信，疑似冲突给候选清单。
> English: [README.md](README.md) · 使用手册：[docs/manual.zh-CN.md](docs/manual.zh-CN.md)

**查你已安装的 agent skills 之间会不会抢同一句触发语。**

多数 skill 工具逐个给 skill 打分（格式/质量/安全），或帮你装更多；
triggercheck 看的是你**已经装好的这一集合**：报出宣称同一触发的
对子，也列出「看着像、其实产物不同可共存」的对子（docx vs pptx）。

只读、离线、零依赖（装了 PyYAML 会用，没有也不需要）。不上传、
不修改任何东西。

## 报告最重要的一件事

三级判定含义完全不同：

- **硬冲突 hard——可信。** 同能力 + 对象重叠 + 共享强触发，或同名
  遮蔽，或同能力内极性对立。冻结留出集上硬档精确率 5/5（样本小，
  见「诚实边界」）。
- **疑似 suspect——候选清单，不是结论。** 相邻能力（搜索 vs 深度
  研究）、一方对象未知、低置信输入。同一留出集上疑似候选只有约
  60% 是真相邻。疑似只表示「值得看一眼」，不表示冲突。
- **兼容 compatible。** 同族但产物不同，列出来让你看到什么被
  故意没报。

每条判定带依据（`--explain`，JSON 恒带）和一句可粘贴进 description
的边界句模板：*"Use when the request is about X; do NOT use for Y —
use \<sibling\> instead."*

## 用法

```sh
triggercheck scan                 # 自动发现 ~/.claude/skills、
                                  # ~/.agents/skills、~/.codex/skills、
                                  # ~/.dsh/skills + 项目级目录
triggercheck scan ~/.claude/skills ~/.dsh/skills --explain
triggercheck check ./my-skills --markdown
triggercheck scan --json > report.json
triggercheck check --inventory inventory.json
python3 triggercheck.py scan ~/.claude/skills   # 不安装直接跑
```

退出码：`0` 无硬冲突，`1` 有硬冲突（`--strict` 时疑似/格式/危险
提示/超预算也算），`2` 输入错误。

抑制已知对子：`--ignore FILE`（JSON 或纯文本行 `name` / `a::b`），
或在 SKILL.md 里写 `<!-- triggercheck: ignore -->` /
`<!-- triggercheck: ignore-pair 对方名 -->`。被抑制的对子会在报告
里计数，不会静默消失。

## 还查什么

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

## 判定方式

规则表（60 个能力域、对象、极性对、动词类、中英触发短语）在
`src/triggercheck/rules.json`，是数据不是代码；欢迎贡献通用能力域，
不接受给单个 skill 加专属词。元词（skill/search/publish/context）
单独出现不构成分类；description 只取前 240 字，正文不参与；无
frontmatter 时 name+标题降级、封顶疑似。

## 诚实边界

- 验证样本小：留出集 28 个硬档 5/5，回归集 4/4；疑似候选精确率
  留出集约 60%。数字与标注见 `evaluate.py`。
- 已知漏检/误报：名字或描述前段塞词、同义动词未对齐
  （generate vs create）、helper 类通用后缀、一词多义
  （home 家居/房产）、极性否定（read-only, never edit）未解析。
- 不做安全扫描、不做安装同步、不做注册表；永不修改或禁用 skill。

## 开发

```sh
python3 -m unittest discover tests
python3 evaluate.py
```

MIT。

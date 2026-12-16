# wenyan-authoring · 文言之笔

一个面向 **文言文、古体与近体诗、词、赋、骈文和文言散文创作** 的开源 agent skill。
它把创作方法读本与可重复运行的形制检查脚本放在一起：一边帮助你安排立意、章法、用词与化用，一边把韵脚、平仄、句式、对偶等能机械核对的部分交给程序。

> 程序只报告「据本工具规则的可商线索」，不替作者决定怎样才算好文章，也不以字数或命中率给文学价值打分。

## 主要能力

| 方向 | 入口 | 输出与边界 |
|---|---|---|
| 近体诗格律、韵脚 | `scripts/check_verse.py` | 五绝、五律、七绝、七律；平水韵／中华新韵；平仄、押韵、多音字与押韵提示 |
| 填词格律 | `scripts/check_verse.py --form 词 --tune <词牌>` | 从本地词谱选最接近的格式，列字声、用韵与可商位置；不代替查原谱 |
| 对偶／对仗 | `scripts/check_parallel.py` | 字数、关键位平仄、重字、粗略义类等**形式提示**；不评价意义、句法或文学价值 |
| 文言散文用词 | `scripts/check_prose.py` | 现代词形、单字、长句等**提示**，不是「文言纯度」评分，也不把长句一律判成欧化 |
| 辞赋用韵 | `scripts/check_fu.py` | 列出各分句末字、实字候选和韵部归属；由作者判断何处置韵、是否换韵 |
| 唐诗宋词成句重合 | `scripts/allusion.py --check` | 对草稿与本地诗词语料做 4–12 字连续字面比对，给出回查优先级；不衡量原创度 |
| 成语典故查询 | `scripts/allusion.py` | 按词条、典源关键词检索成语及其释义、出处线索；引用前须核原典 |
| 唐前散文分代分布 | `scripts/dynasty.py` | 在《全上古三代秦汉三国六朝文》的十五栏中统计连续子串命中；只说明本库观察，不判始见或时代适宜性 |
| 古词义、读音与书证 | `scripts/lookup.py` | 多源查询；本地古汉语字典优先、汉典在线补充、新华字典现代义对照、韵书旧表 |
| 创作方法与批评尺度 | `references/` | 意境与章法、典故与化用、诗话词论、辞赋韵例、古文约束、训诂与版本限制 |

完整的触发条件与操作读本见 [`SKILL.md`](SKILL.md)。核心目标是减少「忘了查韵书」「只凭普通话猜平仄」「把一家诗话当定律」等机械或观念上的失误，而不是批量生成看似古雅的套语。

## 快速开始

只需要 **Python 3.11**（仅标准库；项目在本机 Python 3.11 测试通过），无需安装第三方包或调用大模型。Windows、Linux、macOS 均可直接在仓库根目录运行。

```bash
git clone https://github.com/bhgl0516/wenyan-authoring.git
cd wenyan-authoring

# 一个最简例子
python scripts/check_verse.py --text "白日依山尽，黄河入海流。欲穷千里目，更上一层楼。"

# 填词：词牌必须显式给出
python scripts/check_verse.py --text "一曲新词酒一杯，去年天气旧亭台。夕阳西下几时回？无可奈何花落去，似曾相识燕归来。小园香径独徘徊。" --form 词 --tune 浣溪沙

# JSON 便于其他工具接入
python scripts/check_parallel.py --a "无边落木萧萧下" --b "不尽长江滚滚来" --json
```

常用参数与退出码见 [`SKILL.md`](SKILL.md#脚本速查)。多数查询成功返回 `0`；文件不存在、空输入、未知词牌或非法来源名返回非零，不会在查不到词谱时伪造一个「通过」的结果。

### 无需 API Key；联网范围与宿主配置

**运行本仓库的脚本不需要 API Key、模型账号或任何第三方 Python 包。** 词谱、韵书、字词、典故、诗词语料与分代语料随库提供，核心查询可离线运行。联网仅发生在以下可选情形：

- `scripts/lookup.py` 默认尝试抓取汉典 `zdic.net` 在线页作为补充；加 `--no-network` 就只用本地数据。
- `scripts/fetch_data.py` 用于按上游重新取得或更新数据，正常运行检查不依赖它。
- `scripts/epub.py` 等阅读文库工具只读写你指定的本地文件，不向仓库外上传文稿。

若你的 agent 宿主（DSH、Claude Code、其他编辑器）在第一次使用时要求配置模型服务的 API Key，那是**宿主调用模型本身**的配置，不是本 skill 的依赖。请在该宿主的官方设置或密钥管理界面填写；命令行程序可按其文档使用环境变量，例如（变量名以所用服务为准）：

```bash
# 仅示例：在你的本机终端会话或宿主密钥设置中提供，不要写进仓库文件
export YOUR_PROVIDER_API_KEY="your-api-key"
```

**Key 与隐私卫生**：

1. 不要把密钥、访问令牌、Cookie、个人邮箱或本机绝对路径写进脚本、文档、测试、示例、截图或 issue。
2. 项目的 [`.gitignore`](.gitignore) 已忽略 `.env`、`.env.*`（保留 `.env.example`）及编辑器／缓存文件；这不替代人工检查。
3. 提交前运行 `git status` 与 `git diff --cached`，确认没有 `.env`、真实密钥或个人文稿。若密钥曾进入历史，立刻在服务商处吊销并换新，不要只删当前文件。
4. 贡献示例请使用公版经典、中性教学拟作或自行编写并同意随 MIT 发布的句子。不要提交私人作业、个人语料或带个人目录路径的文件。

### 运行测试

```bash
python -m compileall -q scripts tests
python tests/test_poetry_checks.py
python tests/test_prose_long_sentence.py
```

`.github/workflows/tests.yml` 在 GitHub Actions 上以 Python 3.10、3.11、3.12 运行这些检查。测试不会调用付费或需要密钥的模型接口；如果手动删除了某个可选数据目录，相关用例会明确显示 `skipped`，其余测试继续运行。

## 安装为 skill

### DeepSeek Harness（DSH）

把仓库放到 DSH 会读取的用户技能目录 `~/.agents/skills/wenyan-authoring`：

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/bhgl0516/wenyan-authoring.git ~/.agents/skills/wenyan-authoring
```

Windows PowerShell：

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.agents\skills" | Out-Null
git clone https://github.com/bhgl0516/wenyan-authoring.git "$env:USERPROFILE\.agents\skills\wenyan-authoring"
```

若目标目录已存在，先自行备份或换一个克隆位置。启动或刷新 DSH 后可在技能列表中看到 `wenyan-authoring`；写诗、填词、作赋、写文言散文，或要查韵部、古义、对偶形式时即可调用。仓库的 `SKILL.md` 自带 YAML frontmatter 与使用说明，DSH 之外的 agent 平台也可以按各自 SKILL 规范读取或手工接入。

## 随库数据、来源与许可状态

为便于复现较完整的创作辅助环境，**当前仓库快照随库保存了截至整理时本地已经取得的全部数据**，克隆后无需再运行旧版 README 中的下载命令即可使用诗律、词谱、古汉语字典、典故、诗歌、殆知阁总集及分代语料。

### 内置目录与上游

| 本地目录 | 上游来源 | 上游许可状态 | 对应功能 |
|---|---|---|---|
| `assets/rhyme/` | [charlesix59/chinese_word_rhyme](https://github.com/charlesix59/chinese_word_rhyme) | MIT | 平水韵、词林正韵、新韵、平仄、词谱 |
| `assets/xinhua/`、`assets/allusion/` | [pwxcoo/chinese-xinhua](https://github.com/pwxcoo/chinese-xinhua) | MIT | 汉字／词语、成语典故、歇后语 |
| `assets/poetry/`（含 `tang/`、`songci/`）、`assets/classical/*.json` | [chinese-poetry/chinese-poetry](https://github.com/chinese-poetry/chinese-poetry) | MIT | 唐诗宋词元曲、四书、诗经楚辞、曹操诗等 |
| `assets/guhanyu/` | [ksanaforge/guhanyu](https://github.com/ksanaforge/guhanyu) | **上游仓库未声明开放许可** | 查询时优先使用的本地古汉语字典 |
| `assets/classical/raw/` | [garychowcmu/daizhigev20](https://github.com/garychowcmu/daizhigev20) | **上游仓库未声明开放许可** | 殆知阁《全上古三代秦汉三国六朝文》等原文 |
| `assets/classical/division/`、`assets/classical/division_index.json` | 由上述殆知阁原文生成本项目的派生 JSON | 随原数据，**不主张为 MIT** | 唐前散文分代统计；缺该目录时该功能不可用 |

**许可边界**：根目录 [`LICENSE`](LICENSE) 的 MIT 只覆盖本项目原创代码、测试和文档，不会把第三方数据重新许可为 MIT。三组 MIT 上游数据的许可全文保存在 [`third_party/licenses/`](third_party/licenses)，版权归各自作者。`guhanyu` 与殆知阁数据因上游未声明开放许可，这里只按原样保留上游来源说明供学习、复现与个人创作辅助研究，**不授予超出原权利人许可的权限**；如上游权利人希望补充署名、更正来源或移除数据，请通过仓库 issue 联系。古籍作品本身早已进入公有领域，并不自动意味着现代的标点、校勘、注释、数据库编排或电子转录同样处于公有领域。

### 可选数据与更新命令

`assets/shuowen/` 是**尚未内置**的可选数据（上游 `shuowenjiezi/shuowen` 为 Apache-2.0）。需要说文检索时可自行获取：

```bash
# 可选：说文解字（按需下载，不是运行检查的前置条件）
python scripts/fetch_data.py --shuowen --shuowen-limit 500
```

`scripts/fetch_data.py` 中的下列命令用于**重新下载、修复或按上游最新状态更新**本地数据，不是克隆后的必需步骤：

```bash
python scripts/fetch_data.py --rhyme --include-big       # 韵书与词谱
python scripts/fetch_data.py --xinhua --allusion --poetry --classical
python scripts/fetch_data.py --poetry-full              # 全唐诗、全宋词分片
python scripts/fetch_data.py --guhanyu                  # 古汉语常用字字典
python scripts/fetch_data.py --classical-big --include-big
python scripts/fetch_data.py --classical-divisions       # 由总集原文重新生成分代 JSON
```

注意：`fetch_data.py` 从上游默认分支取文件，上游更新后结果可能变化；覆盖前请自行备份。`--classical-divisions` 依赖 `assets/classical/raw/全上古三代秦汉三国六朝文.txt`。完整来源、对应目录、许可与准确性说明逐项记录在 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)，早期调研及对同类开源项目的学习借鉴见 [`ACKNOWLEDGEMENTS.md`](ACKNOWLEDGEMENTS.md)。

## 项目结构

```text
wenyan-authoring/
├── SKILL.md                  skill 入口：触发条件、体裁工作流、命令与限制
├── README.md
├── LICENSE                   MIT（仅覆盖本项目原创代码、测试与文档）
├── THIRD_PARTY_NOTICES.md    第三方数据来源、许可与分发状态
├── ACKNOWLEDGEMENTS.md       学习借鉴与致谢（非运行依赖）
├── scripts/                  校验、查询、下载与可选的 EPUB 文库工具
├── references/               写作方法、诗话词论、训诂与体例读本
├── tests/                    不联网、确定性回归测试
├── assets/                   随库公开数据与古籍语料（详见来源说明）
├── third_party/licenses/     随库 MIT 第三方数据的许可全文
└── .github/workflows/        GitHub Actions 测试
```

## 设计原则与已知边界

1. **事实与审美分开**：`〇 ● △ ◎ ◇ □ ▣ ■ ◆` 等符号是规则对本工具数据的映射，不是作品分数。传统诗律、词律存在拗救、特殊拗句、领字、衬字、邻韵和多体等复杂情况，脚本采用简化模型，须对照原词谱、韵书和作者惯例复核。
2. **建议不等于禁令**：对偶的流水对、当句对、借对，赋的长句铺陈与转韵，古文的时代仿写和新词入文，都可能是有意的创造。读本提供观察角度，不把一家诗话说成唯一正确标准。
3. **检索不等于证明**：典故数据库的 `derivation` 是线索；改字、转述、骨架仿写未必触发字面重合；某字在本库某栏未见，不等于当时没有使用。重要结论回查原典。
4. **数据和站点可能变化**：汉典、说文在线依赖第三方结构；内置数据有时代、收字、繁简和校勘误差。本工具不提供《辞源》本体，也不以 guhanyu 或新华字典代替历史语文学考证。
5. **隐私与可移植**：仓库只含公开上游数据、中性教学拟作与项目文档，不附个人草稿、本机阅读库路径、私有资料或 API Key；文档中的路径、词牌等均为占位符，示例如无特别说明均为公版名篇或教学拟作。

## 参与贡献

欢迎提交 issue 或 pull request，尤其是带最小复现的错误例、权威原书／韵书依据、传统格律与异体字处理，以及文档中过强或容易误导的措辞。修改检查规则时请同时更新或新增确定性测试；新加入第三方数据时请写清来源、版本与许可状态，不要提交私有语料、真实密钥或个人路径文件。请保持讨论聚焦证据和可验证的行为。

## 致谢与学习参考

本项目在设计与调研中学习过以下开源项目（它们**不是运行时依赖**）：

- [Wscats/poetry-skills](https://github.com/Wscats/poetry-skills)（MIT）：面向诗词生成与查询的 skill，启发了按体裁、格律、用韵、对仗和查询分层的思路。
- [zenstory-ai/oh-story-claudecode](https://github.com/zenstory-ai/oh-story-claudecode)（MIT）：网文写作技能包；其将工作方法写入说明、以工具承担可核查步骤的设计取舍对多 skill 工程有参考价值。
- [hulbji/couyun](https://github.com/hulbji/couyun)（MIT）：「凑韵」诗词格律校验工具；其标记语义与格律检查思路对本项目有启发，本项目在其基础上扩展了词谱、辞赋候选与多音字处理。

详细说明见 [`ACKNOWLEDGEMENTS.md`](ACKNOWLEDGEMENTS.md)。

## License

本项目原创代码、文档与测试采用 [MIT License](LICENSE)，Copyright (c) 2026 bhgl0516。

随库第三方数据的权利与许可各自保留：MIT 上游数据按 [`third_party/licenses/`](third_party/licenses) 的许可文本分发；上游未声明开放许可的数据仅按原样附带来源记录，不在本项目 MIT 覆盖范围内。详见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

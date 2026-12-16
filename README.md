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

常用参数与退出码见 [`SKILL.md`](SKILL.md#脚本速查)。多数查询成功返回 `0`；文件不存在、空输入、未知词牌或非法来源名返回非零，不会在查不到词谱时伪造一个「通过」。

### 运行测试

```bash
python -m compileall -q scripts tests
python tests/test_poetry_checks.py
python tests/test_prose_long_sentence.py
```

`.github/workflows/tests.yml` 会在 GitHub Actions 上以 Python 3.10、3.11、3.12 运行这些检查。克隆后缺少可选未授权数据时，相关测试会明确显示 `skipped`，其余测试继续运行。

## 安装为 skill

### DeepSeek Harness（DSH）

把仓库放到 DSH 会读取的用户技能目录 `~/.agents/skills/wenyan-authoring`：

```bash
mkdir -p ~/.agents/skills
git clone https://github.com/bhgl0516/wenyan-authoring.git ~/.agents/skills/wenyan-authoring
```

Windows PowerShell：

```powershell
git clone https://github.com/bhgl0516/wenyan-authoring.git "$env:USERPROFILE\.agents\skills\wenyan-authoring"
```

若目标目录已存在，先自行备份或换一个克隆位置。启动或刷新 DSH 后可在技能列表中看到 `wenyan-authoring`；写诗、填词、作赋、写文言散文，或要查韵部、古义、对偶形式时即可调用。仓库的 `SKILL.md` 自带 YAML frontmatter 与使用说明，DSH 之外的 agent 平台也可以按各自 SKILL 规范读取或手工接入。

### 数据可用范围

发布版已内置全部 MIT 许可的上游数据，因此**诗律、词谱、对偶、辞赋候选、汉语字词字典、成语与成句字面查询可离线使用**（不看外部站点的实时变化）。下列可选数据因上游未声明开放许可，不随公开仓库分发：

```bash
# 上游未声明许可：先自行确认是否可用，再按需取得；仅存在本机，不提交到 git
python scripts/fetch_data.py --guhanyu
python scripts/fetch_data.py --classical-big --include-big
python scripts/fetch_data.py --classical-divisions
```

- 没有 `guhanyu` 时，`lookup.py` 会跳过它并使用汉典在线、内置新华字典及韵书旧表；离线使用内置来源仍可查。
- 没有殆知阁总集时，`dynasty.py` 的分代统计不可用；内置的 chinese-poetry 诗经、楚辞、四书、曹操诗、唐诗宋词不受影响。
- `fetch_data.py --all` 兼容原有本地仓库用法，也会尝试拉取 `guhanyu`。公开环境的精简安装建议按 [`SKILL.md`](SKILL.md#数据安装与测试) 逐项选择，而不是无脑运行。

许可与来源逐项记录在 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

## 项目结构

```text
wenyan-authoring/
├── SKILL.md                  skill 入口：触发条件、体裁工作流、命令与限制
├── README.md
├── LICENSE                   MIT（覆盖本项目原创代码、测试与文档）
├── THIRD_PARTY_NOTICES.md    第三方数据来源与许可说明
├── scripts/                  校验、查询、下载与可选的 EPUB 文库工具
├── references/               写作方法、诗话词论、训诂与体例读本
├── tests/                    不联网、确定性回归测试
├── assets/                   可离线使用的公开数据（详见许可说明）
├── third_party/licenses/     随库第三方数据的许可全文
└── .github/workflows/        GitHub Actions 测试
```

## 设计原则与已知边界

1. **事实与审美分开**：`〇 ● △ ◎ ◇ □ ▣ ■ ◆` 等符号是规则对本工具数据的映射，不是作品分数。传统诗律、词律存在拗救、特殊拗句、领字、衬字、邻韵和多体等复杂情况，脚本采用简化模型，须对照原词谱、韵书和作者惯例复核。
2. **建议不等于禁令**：对偶的流水对、当句对、借对，赋的长句铺陈与转韵，古文的时代仿写和新词入文，都可能是有意的创造。读本提供观察角度，不把一家诗话说成唯一正确标准。
3. **检索不等于证明**：典故数据库的 `derivation` 是线索；改字、转述、骨架仿写未必触发字面重合；某字在本库某栏未见，不等于当时没有使用。重要结论回查原典。
4. **数据和站点可能变化**：汉典、说文在线依赖第三方结构；内置数据有时代、收字、繁简和校勘误差。本工具不提供《辞源》本体，也不以 guhanyu 或新华字典代替历史语文学考证。
5. **隐私与可移植**：仓库只含公开上游数据与项目文档，不附个人草稿、本机阅读库路径或私有资料；生成文档中的 `<阅读文库目录>`、`<词牌>` 等均为占位符。

## 参与贡献

欢迎提交 issue 或 pull request，尤其是带最小复现的错误例、权威原书／韵书依据、传统格律与异体字处理，以及文档中过强或容易误导的措辞。修改检查规则时请同时更新或新增确定性测试；不要提交从无明确许可的上游取得的整库数据、私有语料或含个人路径的文件。请保持讨论聚焦证据和可验证的行为。

## License

本项目原创代码、文档与测试采用 [MIT License](LICENSE)，Copyright (c) 2026 bhgl0516。
随项目分发的第三方数据继续适用其各自的 MIT 许可与版权声明，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

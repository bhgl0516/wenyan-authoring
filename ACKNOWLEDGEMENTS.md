# 致谢、借鉴与学习来源

本 skill 在设计与调研阶段学习、比较了下列开源项目。**除正文注明的数据来源外，它们不是本项目运行时依赖，也不表示对方为本项目背书。** 本项目原创的编排、缺陷修复、读本与测试按根目录 [`LICENSE`](LICENSE) 的 MIT 发布；下列项目的名称、许可与版权归各自作者。

## 写作技能与方法设计

### [Wscats/poetry-skills](https://github.com/Wscats/poetry-skills) · MIT

- **观察**：面向诗词创作与查询的 skill 工程，将体裁指导、格律、用韵、对仗与检索能力拆开组织。
- **借鉴**：按任务进入不同读本的入口设计，以及「创作方法」与「形式核查」分开呈现。
- **不属本项目**：该项目的作品、脚本和提示词并非本项目代码的复制件；引用与再分发条件仍以其仓库许可证为准。

### [zenstory-ai/oh-story-claudecode](https://github.com/zenstory-ai/oh-story-claudecode) · MIT

- **观察**：面向长篇小说写作的技能包，把审稿、设定、结构、改写等流程写成可组合的 skill。
- **借鉴**：在长文档工程中，将稳定原则写入说明，把可重复核对的步骤交给工具；同时保留作者最终判断。
- **不属本项目**：本项目面向文言与古典诗文，未复制该网文技能包正文、模板或角色设定。

### [hulbji/couyun](https://github.com/hulbji/couyun) · MIT

- **观察**：「凑韵」诗词格律校验项目，用符号呈现格律核对结果，并提供相关字韵与格律查询。
- **借鉴**：对逐字平仄、韵部归属和多音字的标注思路，以及把工具定位为辅助提示而非作品评分。
- **不属本项目**：本项目的 check_verse 等脚本在此基础上扩展了词谱体式选择、赋的候选用韵、成句字面重合、古义查询与时代语料边界；具体代码实现见仓库脚本及测试。

## 数据与语料来源

完整列表、目录映射、重排说明与分发状态见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

| 上游 | 用途 | 许可状态 |
|---|---|---|
| [charlesix59/chinese_word_rhyme](https://github.com/charlesix59/chinese_word_rhyme) | 平水韵、词林正韵、中华新韵、字声与词谱 | MIT |
| [pwxcoo/chinese-xinhua](https://github.com/pwxcoo/chinese-xinhua) | 新华字典、词语、成语典故与歇后语 | MIT |
| [chinese-poetry/chinese-poetry](https://github.com/chinese-poetry/chinese-poetry) | 诗经、楚辞、四书、曹操诗、全唐诗、全宋词、元曲、选本等 | MIT |
| [ksanaforge/guhanyu](https://github.com/ksanaforge/guhanyu) | 古汉语常用字字典数据 | 上游未声明开放许可；不纳入 MIT |
| [garychowcmu/daizhigev20](https://github.com/garychowcmu/daizhigev20) | 殆知阁唐前诗文总集与分代语料底本 | 上游未声明开放许可；不纳入 MIT |
| [shuowenjiezi/shuowen](https://github.com/shuowenjiezi/shuowen) | 可选的说文检索数据（当前未内置） | Apache-2.0 |

## 传统资源

对韵书、词谱、字典、诗话与古籍的引用属于公版文献及其整理本的学习使用。本工具不替代纸本、点校本、注释本或专业机构的检索产品；文中的批评尺度参考历代诗话、词论和古文理论，具体引文以原书为准。

## 贡献与纠错

若发现遗漏的署名、错误的来源链接、上游许可更新、误写的历史信息或过强的规则措辞，欢迎通过仓库 issue／pull request 提供可核对的证据。此处记录的是截至 2026-12-17 的整理状态；第三方项目与数据仍可能独立更新。

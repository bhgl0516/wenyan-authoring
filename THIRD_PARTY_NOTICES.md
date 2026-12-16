# Third-party notices / 第三方数据与许可

最后核对：2026-12-17。

本项目原创代码、测试和文档采用根目录 [`LICENSE`](LICENSE) 中的 MIT License。
**该许可不覆盖任何第三方数据、语料或第三方代码。** 下列各组数据的权利仍归原作者、贡献者或相关权利人，项目不对其重新授权。

## 当前公开快照实际包含的数据

本次公开提交包含作者本地已经取得的全部数据目录（`assets/shuowen/` 除外，见下）。各组上游及许可说明如下：

| 本地目录 | 上游项目 | 上游声明 | 当前快照附带声明 |
|---|---|---|---|
| `assets/rhyme/` | [charlesix59/chinese_word_rhyme](https://github.com/charlesix59/chinese_word_rhyme) | MIT | [`third_party/licenses/chinese_word_rhyme-LICENSE.txt`](third_party/licenses/chinese_word_rhyme-LICENSE.txt) |
| `assets/xinhua/`、`assets/allusion/` | [pwxcoo/chinese-xinhua](https://github.com/pwxcoo/chinese-xinhua) | MIT | [`third_party/licenses/chinese-xinhua-LICENSE.txt`](third_party/licenses/chinese-xinhua-LICENSE.txt) |
| `assets/poetry/`（含 `tang/`、`songci/`、`元曲.json`）、`assets/classical/*.json` | [chinese-poetry/chinese-poetry](https://github.com/chinese-poetry/chinese-poetry) | MIT | [`third_party/licenses/chinese-poetry-LICENSE.txt`](third_party/licenses/chinese-poetry-LICENSE.txt) |
| `assets/guhanyu/` | [ksanaforge/guhanyu](https://github.com/ksanaforge/guhanyu) | **上游仓库未声明开放许可** | 原样附带来源记录，不纳入 MIT |
| `assets/classical/raw/` | [garychowcmu/daizhigev20](https://github.com/garychowcmu/daizhigev20) | **上游仓库未声明开放许可** | 原样附带来源记录，不纳入 MIT |
| `assets/classical/division/`、`assets/classical/division_index.json` | 由上述殆知阁原文经本项目脚本切分得到 | **受原材料权利状态约束，本项目不主张单独许可** | 不纳入 MIT |

### 说明

- 三组 MIT 数据的版权分别归原作者及贡献者所有：Copyright (c) 2018 PWXCOO；Copyright (c) 2023 Charles 闵；Copyright (c) 2016 JackeyGao。再分发这些数据的副本时，请保留本说明及对应许可全文。
- `assets/rhyme/`、`assets/xinhua/`、`assets/allusion/`、`assets/poetry/` 和 `assets/classical/*.json` 由 [`scripts/fetch_data.py`](scripts/fetch_data.py) 从上游取得；`元曲.json` 的来源为 chinese-poetry 的 `元曲/yuanqu.json`。部分文件可能经过本项目脚本重排、筛选或转换，上游原始权利不因转换而改变。
- `assets/guhanyu/` 来自 ksanaforge/guhanyu，上游 README 说明数据由网页文字转为 JSON，但仓库未附可识别许可文件。这里只如实记录来源；**本项目不对该目录授予 MIT 或任何超出原权利人许可的权利。**
- `assets/classical/raw/` 为殆知阁古代文献整理中的《全上古三代秦汉三国六朝文》《六臣注文选》《东汉文纪》《六朝文絜》等电子文本。`assets/classical/division/` 与 `division_index.json` 是基于这些文本的派生统计／检索数据。派生数据的公开分发同样不构成对原文本的再许可，也不影响原材料可能存在的权利。
- 古籍作品本身早已进入公有领域，**不等于**现代点校、标点、注释、数据库整理、电子转录或编排同样处于公有领域。上游仓库未声明开放许可，也不等于相关材料必然受独占版权保护；本通知只记录上游声明状态，不作法律定性。
- 如果你要二次分发、商业使用或公开托管本仓库的完整数据副本，请自行核对各上游仓库的最新说明、许可与所在法域的要求。若上游权利人希望补充署名、更正来源、替换或移除相关数据，请通过仓库 issue 联系维护者。

## 可选且未内置的数据

| 数据 | 上游项目 | 上游声明 | 当前状态 |
|---|---|---|---|
| `assets/shuowen/` | [shuowenjiezi/shuowen](https://github.com/shuowenjiezi/shuowen) | Apache-2.0 | **未随当前快照内置**。需要时按自身情况运行 `python scripts/fetch_data.py --shuowen --shuowen-limit 500`；上游许可原文见其仓库。 |

`.gitignore` 忽略按需下载的 `assets/shuowen/`，避免本地临时文件意外提交。下载或使用某数据不等于取得超出原许可的权利；如上游结构发生变化，下载器可能失效。

## 更新 / 重新取得

`scripts/fetch_data.py` 默认从上游仓库的默认分支读取文件，仅用于按需更新或重新取得数据，不是运行检查的前置步骤。已有文件在未加 `--force` 时通常跳过；上游变化可能带来条数、字段和准确率差异。命令：

```bash
python scripts/fetch_data.py --rhyme --include-big
python scripts/fetch_data.py --xinhua --allusion --poetry --classical
python scripts/fetch_data.py --poetry-full
python scripts/fetch_data.py --guhanyu
python scripts/fetch_data.py --classical-big --include-big
python scripts/fetch_data.py --classical-divisions
```

`--all` 是作者本地兼容用法，会尝试拉取多组数据（含 guhanyu）；公开环境使用前请先看本说明，按需要的条目选用。`--classical-divisions` 依赖总集原文和它的分栏结构，不用于替代权威版本。

## 准确性说明

本项目是写作辅助与检索工具，不是校勘本、法律意见或学术定本。数据可能存在误收、误字、版本差异、覆盖不足与解析失败；涉及原文、音韵、训诂或发表引用时，请核对原书、纸本或权威版本。

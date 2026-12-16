# Third-party notices / 第三方数据与许可

本项目的原创代码、测试和文档采用根目录 [`LICENSE`](LICENSE) 中的 MIT License。
该许可**不覆盖**下列第三方数据；第三方数据继续适用其原有许可。

## 随仓库分发的数据

| 本地目录 | 上游项目 | 上游许可 | 附带声明 |
|---|---|---|---|
| `assets/rhyme/` | [charlesix59/chinese_word_rhyme](https://github.com/charlesix59/chinese_word_rhyme) | MIT | [`third_party/licenses/chinese_word_rhyme-LICENSE.txt`](third_party/licenses/chinese_word_rhyme-LICENSE.txt) |
| `assets/xinhua/`、`assets/allusion/` | [pwxcoo/chinese-xinhua](https://github.com/pwxcoo/chinese-xinhua) | MIT | [`third_party/licenses/chinese-xinhua-LICENSE.txt`](third_party/licenses/chinese-xinhua-LICENSE.txt) |
| `assets/poetry/`、`assets/classical/*.json` | [chinese-poetry/chinese-poetry](https://github.com/chinese-poetry/chinese-poetry) | MIT | [`third_party/licenses/chinese-poetry-LICENSE.txt`](third_party/licenses/chinese-poetry-LICENSE.txt) |

这些数据由 `scripts/fetch_data.py` 从上游取得或经项目脚本整理为 JSON/TXT 副本。
其版权分别归原作者及贡献者所有：Copyright (c) 2018 PWXCOO；
Copyright (c) 2023 Charles 闵；Copyright (c) 2016 JackeyGao。
再分发包含上述数据的副本时，请保留本说明及相关许可全文。

## 不随 GitHub 发布版分发的数据

以下数据可能已存在于作者本机或由使用者自行下载，但**不在公开仓库的提交内容中**：

| 数据 | 上游项目 | 情况 |
|---|---|---|
| `assets/guhanyu/` | [ksanaforge/guhanyu](https://github.com/ksanaforge/guhanyu) | 上游仓库未声明许可；其 README 说明数据由网页文字转为 JSON。 |
| `assets/classical/raw/` | [garychowcmu/daizhigev20](https://github.com/garychowcmu/daizhigev20) | 殆知阁古代文献整理；上游仓库未声明许可。 |
| `assets/classical/division/`、`assets/classical/division_index.json` | 由上述殆知阁文本生成 | 派生数据同样不随发布版分发。 |
| `assets/shuowen/` | [shuowenjiezi/shuowen](https://github.com/shuowenjiezi/shuowen) | 上游为 Apache-2.0；本仓库未内置，可由 `fetch_data.py --shuowen` 按需取得。 |

`.gitignore` 排除了以上路径。`scripts/fetch_data.py` 中的对应选项用于下载，
不等于项目对这些数据授予许可。是否下载、使用或另行分发，由使用者自行核实并遵循
原站条款与适用法律。古籍原文早已进入公有领域，并不自动表示现代标点、
校注、数据库编排或电子转录文本也同样处于公有领域。

## 准确性说明

本项目是写作辅助与检索工具，不是校勘本、法律意见或学术定本。数据可能存在
误收、误字、版本差异、覆盖不足与解析失败；涉及原文、音韵、训诂或发表引用时，
请核对原书、纸本或权威版本。

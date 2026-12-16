#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wenyan-authoring :: check_prose.py

文言散文（辞赋、记序、论说、书启）的用语与长句自检。

**这是提示工具，不是「硬伤」判决**：
  * 词语是否违体取决于拟古的时代与文体：「非常之功」「所以…者」都是古汉语，
    明清文言又吸收了不少近现代白话成分，不能凭词表一刀切。
  * 虚词占比不是「文言度」的科学量度；靠多塞「之乎者也」不会让文章更像古文。
  * 长句在骈赋铺陈中也可能有意为之，超过参考线只供斟酌。

用法:
    python check_prose.py --text "……"
    python check_prose.py --file draft.txt
    python check_prose.py --file draft.txt --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

# ------------------------------------------------------------ 规则表

# 现代双音词 → 文言替代
MODERN_WORDS = {
    "因为": "以／由／因", "所以": "故／是以", "但是": "然／而／顾", "可是": "然／顾",
    "如果": "若／苟／使", "已经": "已／既", "曾经": "尝", "应该": "宜／当",
    "必须": "必／须", "非常": "甚／殊／极", "特别": "尤／殊",
    "你们": "尔／汝", "我们": "吾／予", "他们": "彼／其",
    "什么": "何／奚", "怎么": "何以／奈何", "时候": "时／日",
    "地方": "处／所", "知道": "知／识", "觉得": "以为",
    "问题": "患／弊", "办法": "计／策", "开始": "始／初", "结束": "终／毕",
    "帮助": "助／济", "需要": "须／待", "认为": "以为／谓",
    "提高": "益／增", "完成": "成／讫", "进行": "（删，直接用动词）",
    "加以": "（删，直接用动词）", "予以": "（删，直接用动词）",
    "作出": "（删，直接用动词）", "使用": "用", "得到": "得",
    "存在": "有", "发生": "生／起", "能够": "能／可", "希望": "愿／冀",
    "结果": "果／竟", "原因": "故／由", "内容": "（改具体所指）",
    "现代": "今", "社会": "世／俗", "经济": "财用", "文化": "文教",
    "科学": "格致（旧译）", "经验": "阅历／尝", "影响": "化／被",
    "发展": "长／进", "出现": "见／出", "表示": "示",
}

# 现代虚词 / 欧化标记
MODERN_PARTICLES = {
    "的": "之／（多省略）",
    "了": "矣／已／既",
    "着": "（删，或「方」「正」）",
    "们": "等／辈／曹",
    "被": "为…所",
    "把": "持／执（作介词是近代用法）",
    "给": "与／遗",
    "让": "使／令",
    "得": "（作补语标记「得」是现代用法）",
    "地": "（作状语标记是现代用法）",
    "还": "尚／犹",
    "就": "即／遂",
    "很": "甚／颇",
    "太": "过／太（「太」古已有）",
    "也": "亦",
    "都": "皆／悉／咸",
    "和": "与／及／暨",
    "跟": "与",
    "对": "于",
    "向": "于／之",
    "从": "自／由",
    "到": "至／及",
}

# 句首提顿词：只用于**参考**，不是「必须有」的格式要求。
# 先秦两汉名家名篇多有不以「夫盖」开头的（《过秦论》《师说》起句皆然）。
GOOD_OPENERS = ["夫", "盖", "且", "若夫", "至若", "是以", "是故", "故", "然",
                "然而", "顾", "何则", "惟", "窃", "伏惟", "呜呼", "嗟乎",
                "粤", "爰", "唯"]

# 常见文言虚词/结构字（仅计一个粗略参考占比，不是文言水平评分）
CLASSICAL_MARKERS = set("之乎者也矣焉哉其以于而为则乃亦皆悉咸兮夫盖且故是以然然而若苟使")


# ------------------------------------------------------------ 检查

# 单字虚词的古义语境：紧邻字命中时视作实义/固定搭配，跳过提示。
# **旧实现把字本身也放进了 ctx**：ctx=text[pos-1:pos+2] 必含命中字，
# 而各处 excepts 又都含该字自身，于是 any(e in ctx) 恒真，全部单字被静默放过。
# 现在只检查左右邻字，并从 excepts 中剔除该字本身。
FALSE_POSITIVE_GUARDS = {
    "都": set("京都邑城国大洪江成建"),
    "地": set("天土方州郡山境田野"),
    "就": set("成即乃"),
    "还": set("归返"),
    "和": set("平氏风中人"),
    "太": set("一上子极"),
    "也": set("者夫"),
    "得": set("失无非"),
    "对": set("曰策"),
    "向": set("者使"),
    "从": set("者之自"),
    "到": set("达"),
    "的": set("目确端标靶"),
    "着": set("衣手书眼"),
    "被": set("发褐服泽覆"),
    "了": set("不未明"),
}

# 古已有之、不能一律判为「现代词」的常见词，给出辨义提示
WORD_NOTES = {
    "所以": "古已有之：文言多作「用来……的」「……的原因」（如「师者，所以传道受业解惑也」）；现代作因果连词。",
    "非常": "古已有之：「非常之功」「非常之人」= 非同寻常；现代作程度副词「非常好」为后起。",
    "因为": "古汉语多分用「因」「为」；连用须核所拟时代与语体。",
    "但是": "文言「但」常作「只、仅」，「是」可作代词；连词「但是」为后起。",
    "如果": "文言多用「若、苟、使、如」；「如果」连用为后起。",
    "已经": "文言多说「已、既」；「已经」连用为后起。",
    "曾经": "文言多说「尝」；「曾经」连用多见于后世诗文，须核时代。",
    "我们": "文言多用「吾、予、我、吾辈、吾曹」；「我们」是近代白话。",
    "什么": "文言多用「何、奚、胡、曷」。",
    "怎么": "文言多用「何、何以、奈何」。",
    "时候": "文言多说「时、日、候」；「时候」后起。",
    "地方": "古汉语「地方千里」是「地」+「方」= 土地纵横；现代「地方」指处所，为后起。",
    "开始": "文言多说「始、初、肇」。",
    "结束": "文言多说「终、毕、竟、已」。",
    "需要": "文言多用「须、待、欲」。",
    "认为": "文言多见「以为、谓、意」。",
    "完成": "文言多用「成、毕、讫、卒」。",
    "进行": "现代动词化标记，文言多直接用动词。",
    "加以": "文言可作「加以恩礼」之类，但多为「加之以…」的省略；现代用法须辨。",
    "予以": "后起双音动词；文言多用「与」。",
    "作出": "现代双音动词；文言多用「为、作」。",
    "社会": "古汉语「社」与「会」各有其义；现代意义的「社会」为后起。",
    "经济": "古义「经世济民、经邦济国」；现代「经济」为后起。",
    "科学": "后起词；文言无此概念。",
    "发展": "现代双音动词；文言多用「长、进、广」。",
    "出现": "文言多用「见、出」。",
    "表示": "文言多用「示、表」。",
}


def _guarded(text: str, pos: int) -> bool:
    """判断某单字虚词的命中是否为实义误报。"""
    ch = text[pos]
    # 句末「也」多为文言语气词（「…也」「…矣也」），不是现代副词「也＝亦」
    if ch == "也" and (pos + 1 >= len(text) or text[pos + 1] in "，。！？；、,.!?;：:”』」）)"):
        return True
    adj = ""
    if pos > 0:
        adj += text[pos - 1]
    if pos + 1 < len(text):
        adj += text[pos + 1]
    excepts = FALSE_POSITIVE_GUARDS.get(ch, set()) - {ch}
    return any(e in adj for e in excepts)


def _opener_hits(text: str) -> list[str]:
    """真正位于句首的提顿词（旧实现用 `g in text`，会把「丈夫」的夫算作句首夫）。"""
    starts = [0]
    for m in re.finditer(r"[。！？；\n]", text):
        j = m.end()
        while j < len(text) and text[j] in " \u3000\t“\"『「（(":
            j += 1
        starts.append(j)
    hits: list[str] = []
    for i in starts:
        for g in sorted(GOOD_OPENERS, key=len, reverse=True):
            if text.startswith(g, i):
                hits.append(g)
                break
    return hits


def find_all(text: str, keys) -> list[tuple[str, int]]:
    hits = []
    for k in keys:
        for m in re.finditer(re.escape(k), text):
            hits.append((k, m.start()))
    return sorted(hits, key=lambda x: x[1])


def context(text: str, pos: int, width: int = 12) -> str:
    a = max(0, pos - width)
    b = min(len(text), pos + width + 1)
    return ("…" if a else "") + text[a:b] + ("…" if b < len(text) else "")


def check(text: str) -> dict:
    body = "".join(c for c in text if c not in " \u3000\n\r\t")
    report: dict = {
        "字数": len(body),
        "提示": [],
        "参考": {},
    }

    # 1. 双音词：一律作「须核对」的提示，不判硬伤
    covered: set[int] = set()
    for k, pos in find_all(text, MODERN_WORDS):
        # 明确可辨的古义结构直接放行，不再占一条「提示」
        if k == "非常" and re.match(r"非常(?:之|人|事|功|谋|物|遇|才|材|器|典|礼)", text[pos:]):
            continue
        if k == "地方" and re.match(r"地方(?:数)?[百千万]里", text[pos:]):
            continue
        covered.update(range(pos, pos + len(k)))
        note = WORD_NOTES.get(k, "")
        # 有古义说明的词（非常/所以/地方…）先辨义，不先劝人换掉
        if note:
            suggestion = note + f"（若确为现代用法，可作：{MODERN_WORDS[k]}）"
        else:
            suggestion = MODERN_WORDS[k]
        report["提示"].append({
            "类型": "双音词·须按拟古时代与语境核对",
            "强度": "宜核对",
            "词": k,
            "位置": pos,
            "建议": suggestion,
            "上下文": context(text, pos),
        })

    # 2. 单字：古汉语中多有实义或固定搭配，一律只作「可商」
    for k, pos in find_all(text, MODERN_PARTICLES):
        if pos in covered or _guarded(text, pos):
            continue
        report["提示"].append({
            "类型": "单字·须看句法是否现代虚词用法",
            "强度": "可商",
            "词": k,
            "位置": pos,
            "建议": MODERN_PARTICLES[k] + "（该字古有实义；邻字已作弱排除，仍须看句法）",
            "上下文": context(text, pos),
        })

    # 3. 长句检测（散文句读）
    #
    # 判据是「最长无标点连续串」，不是「去掉标点后剩多少字」——
    # 文言长句靠逗号断气，「客顾群燕而长喟曰：'昔有玄鸟，翦玉披霜，导百禽
    # 而顺候，课衔泥以营巢'」是四个短句，不是一句 29 字。旧实现剥标点后
    # 统计总量，把成段的骈句误判为欧化长句（玄鸟赋实测 6 处全是误报）。
    for m in re.finditer(r"[^。！？；\n]+", text):
        s = m.group(0)
        if not s.strip():
            continue
        # 每个逗号/顿号/冒号切开的片段单独量长度，取最长者
        segs = [x for x in re.split(r"[，、：,:;；\u3000\s]+", s) if x]
        if not segs:
            continue
        longest = max(segs, key=len)
        # 上限 24 字：文言偶句常见 7-9 字（如「先天下之忧而忧」8 字），
        # 骈句 10-12 字亦属正常；超过 24 字才确属散漫。
        # 回归测试见 scripts/_test_long_sentence.py
        if len(longest) > 24:
            report["提示"].append({
                "类型": "长句·超过24字无停顿（只供斟酌）",
                "强度": "可商",
                "词": f"最长 {len(longest)} 字无停顿",
                "位置": m.start(),
                "建议": "文言以短句断气为常，可酌加句读或拆分；若为律赋长联、铺陈或有意仿古，"
                        "不必为凑四六字硬拆。长句本身不等于欧化，也不构成硬伤",
                "上下文": longest[:40],
            })

    # 4. 参考指标（不是评分，不据此下结论）
    report["参考"]["句首提顿词"] = _opener_hits(text)
    if body:
        n_marker = sum(1 for c in body if c in CLASSICAL_MARKERS)
        report["参考"]["常见虚词/结构字占比"] = round(n_marker / len(body), 3)
    report["参考"]["称谓词"] = [t for t in ("陛下", "臣", "孤", "寡人") if t in text]
    report["说明"] = (
        "词表只覆盖常见嫌疑，未命中不等于合古；词语是否违体须结合所拟时代、文体、句法判断。"
        "「常见虚词/结构字占比」只是字频参考，不是文言度或文采评分。")

    return report


def render(r: dict) -> str:
    out = [f"═══ 文言散文用语提示 ── 共 {r['字数']} 字 ═══", ""]
    out.append("说明：以下为风格/时代用语核对线索，不是「硬伤」判决。")
    out.append("指标是参考，不据此判文言水平；请按所拟时代、文体与句法判断。")
    out.append("")
    ref = r.get("参考") or {}
    if ref.get("句首提顿词"):
        out.append(f"句首提顿词（参考，有则加分、无则不强求）：{'、'.join(ref['句首提顿词'])}")
    if ref.get("常见虚词/结构字占比") is not None:
        out.append(f"常见虚词/结构字占比（纯字频参考，不代表文言度）：{ref['常见虚词/结构字占比']:.1%}")
    if ref.get("称谓词"):
        out.append(f"称谓词（须与身份场合相符，工具不判）：{'、'.join(ref['称谓词'])}")
    out.append("")
    if r["提示"]:
        out.append(f"【待斟酌 {len(r['提示'])} 处】")
        for p in r["提示"]:
            out.append(f"  ⚠ [{p.get('强度','可商')}｜{p['类型']}] 「{p['词']}」→ {p['建议']}")
            if p["上下文"]:
                out.append(f"      {p['上下文']}")
        out.append("")
    else:
        out.append("词表范围内未见可提示的用语。")
        out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="文言散文用字断代自检")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--text")
    src.add_argument("--file")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.file:
        p = Path(args.file)
        if not p.exists():
            print(f"文件不存在：{p}", file=sys.stderr)
            return 2
        text = p.read_text(encoding="utf-8")
    else:
        text = args.text
    r = check(text)
    print(json.dumps(r, ensure_ascii=False, indent=2) if args.json else render(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())

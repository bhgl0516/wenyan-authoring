#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wenyan-authoring :: dynasty.py

唐前散文语料中字/词的**分代分布查询（参考）** —— 只能说明「本语料库哪些分代栏
出现过这个字串、出现几次」，不能独自回答「这个词是不是这个时代才有的／这个时代
能不能用」。

背景：单靠字典查不到断代。字典告诉你一个字的义项，却不告诉你这个义项
在哪一代开始通行、哪一代起废用。写作时最容易犯的错，就是把晚出的词
塞进早代文体里（写汉魏用「情绪」，写先秦用「时代」），而字典不会拦你。

本模块的做法：拿 assets/classical/division/ 下按代切分的语料做字面统计——
统计字串在各代栏的出现次数，并按各栏汉字数折算每万字频次。
它的有效结论只有一类：「在这个语料里，哪几栏能查到、频次相对如何」。
首见代不等于造词代；未见不等于不存在；频次高低不等于规范上的可用/不可用。

用法:
    python dynasty.py 情绪              # 查「情绪」各代分布
    python dynasty.py 悲 --char         # 单字
    python dynasty.py 逍遥 --json       # JSON 输出
    python dynasty.py --list            # 列出可用的代
    python dynasty.py 悲 --era 西汉      # 只看某代里这个词怎么用（上下文）

判读原则：
  * 频次不是判定的全部。某代语料体量小（如秦约 7.8 千汉字），一个词出现 1 次
    就会算出很高的归一化频次。所以看**代际跨度**比看单代峰值可靠。
  * 词首次出现代 ≠ 该代才造出这个词。传世文献有散佚，早代材料留存少，
    会造成「首见代偏晚」的系统性误差。宁可说「早代未见」而非「早代没有」。
  * 本库只有「全上古三代秦汉三国六朝文」一路辑佚散文，先秦栏不含诸子专书，
    也不含诗歌韵文；两汉分栏按主要朝代粗分（全汉文→西汉、全后汉文→东汉），
    存在作者跨代与作品误收。匹配是连续子串计数，未分词、未消歧，多字词可能
    把跨词边界的偶然字面重叠也计入。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLASSICAL = ROOT / "assets" / "classical"
DIVISION_DIR = CLASSICAL / "division"
INDEX_FILE = CLASSICAL / "division_index.json"

# 年代顺序 —— 断代判定依赖这个序，不能乱
ERA_ORDER = [
    "上古三代", "秦", "西汉", "东汉", "三国", "两晋",
    "刘宋", "南齐", "梁", "陈", "北魏", "北齐", "北周", "隋", "先唐",
]

_ERA_BY_DIV = {
    "全上古三代文": "上古三代", "全秦文": "秦", "全汉文": "西汉",
    "全后汉文": "东汉", "全三国文": "三国", "全晋文": "两晋",
    "全宋文": "刘宋", "全齐文": "南齐", "全粱文": "梁", "全陈文": "陈",
    "全后魏文": "北魏", "全北齐文": "北齐", "全后周文": "北周",
    "全隋文": "隋", "先唐文": "先唐",
}


def _load_index() -> dict:
    if not INDEX_FILE.exists():
        return {}
    return json.loads(INDEX_FILE.read_text(encoding="utf-8"))


_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")


def _cjk_len(s: str) -> int:
    """只数汉字，排除标点/空白，作为每万字归一化的分母。"""
    return len(_CJK_RE.findall(s))


def available_eras() -> list[tuple[str, int]]:
    """返回 [(代名, 汉字数), ...]，按年代序。"""
    divisions = _load_divisions()
    out = [(era, _cjk_len("".join(paras))) for era, paras in divisions.items()]
    return sorted(out, key=lambda x: ERA_ORDER.index(x[0])
                  if x[0] in ERA_ORDER else 99)


def _load_divisions() -> dict[str, list[str]]:
    """{代名: [段落, ...]}"""
    idx = _load_index()
    data = {}
    for div, meta in idx.items():
        p = DIVISION_DIR / f"{div}.json"
        if p.exists():
            data[meta["era"]] = json.loads(p.read_text(encoding="utf-8"))
    return data


def scan(term: str, char_mode: bool = False) -> dict:
    """统计 term 在各代的字面出现次数（未分词子串匹配）。

    char_mode 只影响输出标签；单字与多字走同一 count 计算。
    """
    divisions = _load_divisions()
    if not divisions:
        return {"error": "语料未就绪，先跑 fetch_data.py --classical --classical-big --classical-divisions"}

    hits: dict[str, dict] = {}
    era_chars: dict[str, int] = {}
    for era, paras in divisions.items():
        text = "".join(paras)
        chars = _cjk_len(text)
        era_chars[era] = chars
        n = text.count(term)
        if n:
            hits[era] = {"count": n, "chars": chars,
                         "per_10k": round(n / chars * 10000, 3) if chars else 0}

    ordered = [e for e in ERA_ORDER if e in divisions]
    first = next((e for e in ordered if e in hits), None)
    last = next((e for e in reversed(ordered) if e in hits), None)

    # 分布跨度：命中代占全部代的比例。跨度越大说明用词越"通代"。
    span = (len(hits) / len(ordered)) if ordered else 0

    return {
        "term": term,
        "mode": "字" if char_mode else "词",
        "hits": {e: hits[e] for e in ordered if e in hits},
        "missing": [e for e in ordered if e not in hits],
        "first_era": first,
        "last_era": last,
        "span_ratio": round(span, 3),
        "total": sum(h["count"] for h in hits.values()),
        "era_chars": era_chars,
        "method": "连续子串计数，未分词、未消歧；chars 与 per_10k 仅按汉字计，不含标点。",
    }


def verdict(res: dict) -> str:
    """把分布译成**描述性**判读，不输出「可用／不可用／始见于某代」的规范判决。"""
    if res.get("error"):
        return res["error"]
    if not res.get("hits"):
        return (f"「{res['term']}」在本语料（唐前辑佚散文，15 个分代栏）中未见。"
                "这不等于该词不存在或当时不能用：本库不收诸子专书、诗歌韵文，"
                "也有散佚。请另查 guhanyu 字义、汉典书证及对应时代的专书。")

    first, last = res["first_era"], res["last_era"]
    total, n_hit = res["total"], len(res["hits"])
    era_chars = res.get("era_chars") or {}
    total_chars = sum(era_chars.values())
    lines = [
        f"本库统计：字面串「{res['term']}」见于 {n_hit}/{len(era_chars) or 15} 个分代栏，"
        f"最早栏 {first}、最晚栏 {last}，共 {total} 次（未分词子串计数）。",
    ]
    if total_chars:
        lines.append(f"全库约 {total_chars:,} 个汉字；这些只是语料内频次，不是通行度或规范评价。")
    if "上古三代" in era_chars:
        pre = era_chars["上古三代"]
        lines.append(
            f"特别注意：上古三代栏仅约 {pre:,} 个汉字，为辑佚散文且不含诸子专书，"
            "在该栏未见或频次低，不能推出先秦无此词、也不能推出先秦可用。")
    lines.append("频次高不等于当时通行的唯一写法，频次低不等于冷僻不雅；"
                 "「首见栏」只是本库最早命中栏，不是真实造词年代。")
    if len(res["term"]) > 1:
        lines.append("多字词为连续字面匹配：可能是真实成词，也可能是跨词边界重叠；"
                     "组合首见晚不等于其中各字晚出。")
    return " ".join(lines)


def contexts(term: str, era: str, window: int = 24, limit: int = 6) -> list[str]:
    """取该词在某代的上下文片段。"""
    divisions = _load_divisions()
    paras = divisions.get(era, [])
    out = []
    for p in paras:
        for m in re.finditer(re.escape(term), p):
            a = max(0, m.start() - window)
            b = min(len(p), m.end() + window)
            frag = ("…" if a else "") + p[a:b] + ("…" if b < len(p) else "")
            out.append(frag)
            if len(out) >= limit:
                return out
    return out


def render_human(res: dict, show_ctx: str = "") -> str:
    if res.get("error"):
        return "✗ " + res["error"]

    bar_width = 22
    lines = [f"═══ 断代 · {res['mode']}「{res['term']}」═══", ""]

    divisions = _load_divisions()
    ordered = [e for e in ERA_ORDER if e in divisions]
    peak = max((h["per_10k"] for h in res["hits"].values()), default=0) or 1

    for era in ordered:
        h = res["hits"].get(era)
        if h:
            w = max(1, int(h["per_10k"] / peak * bar_width))
            lines.append(f"  {era:<6} {'█' * w:<{bar_width}} "
                         f"{h['count']:>4} 例  {h['per_10k']:>7.3f}/万字")
        else:
            lines.append(f"  {era:<6} {'·':<{bar_width}} {'—':>4}     未见")

    lines += ["", "描述性判读（非规范判决）：", "  " + verdict(res)]

    if show_ctx and show_ctx in res["hits"]:
        lines += ["", f"[{show_ctx} 用例]"]
        for c in contexts(res["term"], show_ctx):
            lines.append("  · " + c)
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="用字/词断代查询（基于《全上古三代秦汉三国六朝文》按代切分）")
    ap.add_argument("term", nargs="?", help="要查的字或词")
    ap.add_argument("--char", action="store_true", help="按单字统计")
    ap.add_argument("--era", default="", help="显示该代的用例上下文")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--list", action="store_true", help="列出可用代及字数")
    args = ap.parse_args()

    if args.list:
        print("本库分代栏（唐前辑佚散文，按年代序；字数为汉字数，不含标点）：")
        for era, chars in available_eras():
            print(f"  {era:<8} {chars:>9,} 字")
        return 0

    if not args.term:
        ap.print_help()
        return 1

    res = scan(args.term, char_mode=args.char or len(args.term) == 1)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(render_human(res, args.era))
    return 0


if __name__ == "__main__":
    sys.exit(main())

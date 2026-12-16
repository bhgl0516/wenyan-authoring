#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wenyan-authoring :: allusion.py

两件事：

  1. 典故查询 —— 从成语典（30,895 条，每条带典源出处）反查典故。
     用途是「化用」：先想清楚要表达的「意」，再从此处找同构的典。

  2. 仿写检测 —— 把草稿跟本地语料库做 n-gram 比对，标出与名篇重合的片段。
     用途是自查：是**有意化用**，还是**不自觉仿写**。

设计立场:
    * 仿写检测是**字面重合查询**，不是抄袭／原创性判决。
      与古人重合有多种情形：明引成句、有意用典、固定熟语、题材套语，
      以及不自觉沿袭。长度只是回查优先级的线索，不是定性依据。
    * 成语典的 derivation 字段是核心价值——没有典源的成语查不出来同构关系。

用法:
    # 典故查询
    python allusion.py --word "辽东鹤"
    python allusion.py --search 鹤
    python allusion.py --search 柳 --list-deriv
    python allusion.py --from 世说新语

    # 仿写检测
    python allusion.py --check "霜天寥廓。正西风紧，木叶纷落。"
    python allusion.py --check-file draft.txt
    python allusion.py --check "..." --min-n 5 --top 20
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ALLUSION_DIR = ASSETS / "allusion"
POETRY_DIR = ASSETS / "poetry"

# n-gram 分档。仅作回查优先级的经验阈值，不是经语料标定的概率模型。
# 越长的连续重合通常越值得核对出处，但长句也可能是公共套语、化用或转述。
TIER_HEAVY = 7   # 连续 ≥7 字重合 —— 较长重合，优先回查
TIER_MID = 5     # 连续 5-6 字 —— 中等重合
# 4 字 —— 提示

# 索引的 n-gram 长度范围。MIN 以下不索引（短字面偶合多）；MAX 截断超长匹配以免索引过大。
MIN_GRAM = 4
MAX_GRAM = 12

# 标点/空白清理：比对时只留汉字，避免标点差异造成漏匹配。
_PUNCT = re.compile(r"[^\u4e00-\u9fff]+")

# 撞率天然极高、不构成「仿写」的常见词组。命中这些不报。
# 原则：只要它本身是固定熟语/成语，撞了也不说明问题。
COMMON_PHRASES = {
    "明月清风", "清风明月", "春色满园", "花好月圆", "山明水秀",
    "天涯海角", "万紫千红", "天长地久", "风花雪月", "金风玉露",
    "无可奈何", "似曾相识", "似水流年", "光阴似箭", "白驹过隙",
    "不知何处", "何处春风", "一片冰心", "落花流水", "月白风清",
    "天高地远", "云淡风轻", "雨过天晴", "鸟语花香", "山清水秀",
    "天长日暮", "一往情深", "百转千回", "千丝万缕", "物是人非",
    "沧海桑田", "悲欢离合", "阴晴圆缺", "花开花落", "云卷云舒",
}


# ---------------------------------------------------------------- 数据加载

_cache: dict[str, object] = {}


def idioms() -> list[dict]:
    if "idioms" not in _cache:
        p = ALLUSION_DIR / "idiom.json"
        if not p.exists():
            _cache["idioms"] = []
        else:
            _cache["idioms"] = json.loads(p.read_text(encoding="utf-8"))
    return _cache["idioms"]  # type: ignore[return-value]


def _iter_corpus_file(path: Path):
    """产出 (句子, 作者, 题名) —— 逐一适配三种 schema。"""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return
    if not isinstance(data, list):
        return
    for item in data:
        if not isinstance(item, dict):
            continue
        author = item.get("author") or ""
        # 词用 rhythmic，诗用 title
        title = item.get("rhythmic") or item.get("title") or item.get("section") or ""
        paras = item.get("paragraphs") or item.get("content") or []
        if isinstance(paras, str):
            paras = [paras]
        for line in paras:
            if not isinstance(line, str):
                continue
            # 长句按标点切成小句再入库，否则整段跟整段比，颗粒太粗
            for chunk in re.split(r"[，。、；：？！,.;:?!]", line):
                chunk = _PUNCT.sub("", chunk)
                if len(chunk) >= 4:
                    yield chunk, author, title


def corpus(verbose: bool = False) -> dict[str, list[tuple[str, str]]]:
    """建索引：n-gram（n = 4..MAX_GRAM）-> [(作者, 题名), ...]

    必须存满 4..MAX_GRAM 全部长度，因为查询端 _longest_match_at 是靠
    「逐字延长、每步查表」来求最长匹配的。若只存 4-gram，
    延长到第 5 字时查不到 key，匹配就会永远卡在 4 字——
    这正是「今宵酒醒何处」（6 字，与柳永逐字相同）没被报成重的原因。

    MAX_GRAM 取 12：覆盖最长的成句照搬，又不至于让索引爆炸。
    """
    key = "corpus"
    if key in _cache:
        return _cache[key]  # type: ignore[return-value]

    index: dict[str, list[tuple[str, str]]] = defaultdict(list)
    files: list[Path] = []
    if POETRY_DIR.exists():
        files += sorted(POETRY_DIR.glob("*.json"))
        for sub in ("tang", "songci"):
            d = POETRY_DIR / sub
            if d.exists():
                files += sorted(d.glob("*.json"))

    n_line = 0
    for f in files:
        for line, author, title in _iter_corpus_file(f):
            n_line += 1
            gm = len(line)
            for n in range(MIN_GRAM, min(MAX_GRAM, gm) + 1):
                for i in range(gm - n + 1):
                    slot = index[line[i:i + n]]
                    ref = (author, title)
                    if not slot or slot[-1] != ref:
                        slot.append(ref)
    if verbose:
        print(f"  [语料] {len(files)} 个文件 / {n_line:,} 行 / {len(index):,} 个 n-gram",
              file=sys.stderr)
    _cache[key] = index
    return index


# ---------------------------------------------------------------- 典故查询

def cmd_word(word: str, show_example: bool) -> None:
    hits = [r for r in idioms() if r.get("word") == word]
    if not hits:
        # 退化为包含匹配，提示用户
        hits = [r for r in idioms() if word in (r.get("word") or "")]
        if hits:
            print(f"（未找到精确词条「{word}」，以下是包含它的词条）\n")
    if not hits:
        print(f"成语典中无「{word}」。")
        print("提示：典故不限于成语。可试 --search <关键字> 按字搜，")
        print("      或到 ctext.org / cnkgraph.com 查非成语类的典源。")
        return
    for r in hits:
        print(f"【{r.get('word','')}】 {r.get('pinyin','')}")
        if r.get("explanation"):
            print(f"  释义：{r['explanation']}")
        if r.get("derivation"):
            print(f"  典源：{r['derivation']}")
        if show_example and r.get("example"):
            print(f"  用例：{r['example']}")
        print()


def cmd_search(kw: str, list_deriv: bool, limit: int) -> None:
    hits = [r for r in idioms() if kw in (r.get("word") or "")]
    print(f"含「{kw}」的成语 {len(hits)} 条" + (f"（显示前 {limit}）" if len(hits) > limit else ""))
    print()
    for r in hits[:limit]:
        if list_deriv:
            print(f"【{r.get('word','')}】")
            print(f"  {r.get('explanation','')}")
            print(f"  典源：{r.get('derivation','（无）')}")
            print()
        else:
            print(f"  {r.get('word','')}  {r.get('pinyin','')}")
            print(f"    {r.get('explanation','')[:70]}")
    if len(hits) > limit:
        print(f"\n…另有 {len(hits)-limit} 条，用 --limit 调大。")


def cmd_from(source: str, limit: int) -> None:
    """按典源出处搜。比按字搜更接近「我要找一个故事」的用法。"""
    hits = [r for r in idioms() if source in (r.get("derivation") or "")]
    print(f"典源含「{source}」的成语 {len(hits)} 条\n")
    for r in hits[:limit]:
        print(f"【{r.get('word','')}】 {r.get('explanation','')[:60]}")
        print(f"  典源：{r.get('derivation','')}")
        print()
    if len(hits) > limit:
        print(f"…另有 {len(hits)-limit} 条")


# ---------------------------------------------------------------- 仿写检测

def _longest_match_at(text: str, i: int, index: dict) -> int:
    """从 text[i] 起能匹配到的最长长度。

    从 MIN_GRAM 起，逐字延长，每延长一字就查表。因为索引里存满了
    MIN_GRAM..MAX_GRAM 各长度，所以每一步都能命中或落空，最长匹配是准的。
    """
    if i + MIN_GRAM > len(text):
        return 0
    if text[i:i + MIN_GRAM] not in index:
        return 0
    n = MIN_GRAM
    while (i + n + 1 <= len(text)
           and n + 1 <= MAX_GRAM
           and text[i:i + n + 1] in index):
        n += 1
    return n


def find_overlaps(text: str, index: dict, min_n: int = 4) -> list[dict]:
    """滑动窗口找最长匹配，做非极大抑制（同一位置只留最长的一条）。"""
    clean = _PUNCT.sub("", text)
    out: list[dict] = []
    i = 0
    while i < len(clean):
        n = _longest_match_at(clean, i, index)
        if n >= min_n:
            frag = clean[i:i + n]
            if frag in COMMON_PHRASES:
                i += 1
                continue
            # 同一作者/篇名可能在索引里多次出现，显示前按来源去重
            refs = list(dict.fromkeys(index.get(frag, [])))
            out.append({
                "frag": frag,
                "pos": i,
                "n": n,
                "refs": refs[:4],
                "nrefs": len(refs),
            })
            i += n          # 非极大抑制：跳过已匹配部分
        else:
            i += 1
    return out


def _tier(n: int) -> str:
    if n >= TIER_HEAVY:
        return "长"
    if n >= TIER_MID:
        return "中"
    return "短"


def cmd_check(text: str, min_n: int, top: int, verbose: bool) -> int:
    index = corpus(verbose=verbose)
    if not index:
        print("语料库为空。先运行：")
        print("  python scripts/fetch_data.py --poetry          # 选本（小）")
        print("  python scripts/fetch_data.py --poetry-full    # 全量（~40MB，覆盖面更好）")
        return 1

    hits = find_overlaps(text, index, min_n)
    hits.sort(key=lambda h: (-h["n"], h["pos"]))

    clean = _PUNCT.sub("", text)
    print("═══ 古人成句字面重合查询（仿写自查参考，非抄袭判决） ═══")
    print(f"比对语料：{len(index):,} 个 4–{MAX_GRAM} 字 n-gram 条目")
    print(f"稿件长度：{len(clean)} 字")
    print()

    if not hits:
        print("未发现与古人成句的显著重合。")
        print("（这不等于原创性已过关——骨架仿写可能逐字不撞，见 references/典故与化用.md 第二节）")
        return 0

    heavy = [h for h in hits if h["n"] >= TIER_HEAVY]
    mid = [h for h in hits if TIER_MID <= h["n"] < TIER_HEAVY]

    for h in hits[:top]:
        t = _tier(h["n"])
        mark = {"长": "■", "中": "▣", "短": "□"}[t]
        print(f"{mark} [{t}] {h['frag']}   （{h['n']} 字重合，见于 {h['nrefs']} 个作者/篇名来源）")
        for au, ti in h["refs"]:
            who = au or "佚名"
            what = f"《{ti}》" if ti else ""
            print(f"      {who}{what}")
        print()

    if len(hits) > top:
        print(f"…另有 {len(hits)-top} 条，用 --top 调大。\n")

    print("─" * 52)
    if heavy:
        print(f"■ 长 {len(heavy)} 处（≥{TIER_HEAVY} 字连续重合）——优先回查原作，辨明明引、有意化用或不自觉沿袭")
    if mid:
        print(f"▣ 中 {len(mid)} 处（{TIER_MID}-{TIER_HEAVY-1} 字）——核对是否化用成句、固定搭配或偶然同词")
    print(f"□ 短 {len(hits)-len(heavy)-len(mid)} 处（约 4 字）——短字面重合较常见，不等于仿写")
    print()
    print("看到「长」「中」时问：这是明引／有意化用／公共套语，还是不自觉沿袭？")
    print("  有意借用 → 可保留，宜知出处与借用层次，必要时注明")
    print("  不自觉沿袭 → 查原作，按自己的构思重铸，不必机械换字")
    print()
    print("判定标准见 references/典故与化用.md 第二节。")
    print("注意：骨架仿写可以逐字不撞——本检测只兜字面层。")
    return 0


# ---------------------------------------------------------------- 入口

def main() -> int:
    ap = argparse.ArgumentParser(
        description="典故查询 + 仿写检测",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--word", help="精确查一个成语/典故")
    g.add_argument("--search", help="按字搜成语")
    g.add_argument("--from", dest="from_src", help="按典源出处搜（如：世说新语）")
    g.add_argument("--check", help="对一段文字做仿写检测")
    g.add_argument("--check-file", help="对文件做仿写检测")

    ap.add_argument("--list-deriv", action="store_true", help="搜索时列出典源全文")
    ap.add_argument("--show-example", action="store_true", help="查询时显示用例")
    ap.add_argument("--limit", type=int, default=30, help="搜索返回上限")
    ap.add_argument("--min-n", type=int, default=4, help="检测最小重合字数")
    ap.add_argument("--top", type=int, default=15, help="检测显示条数")
    ap.add_argument("--verbose", action="store_true", help="显示语料加载统计")
    args = ap.parse_args()
    if not (MIN_GRAM <= args.min_n <= MAX_GRAM):
        ap.error(f"--min-n 须在 {MIN_GRAM}–{MAX_GRAM} 之间（索引只覆盖这一长度范围）")
    if args.top < 1 or args.limit < 1:
        ap.error("--top 与 --limit 须为正整数")

    if not idioms() and (args.word or args.search or args.from_src):
        print("典故库为空。先运行：python scripts/fetch_data.py --allusion")
        return 1

    if args.word:
        cmd_word(args.word, args.show_example)
        return 0
    if args.search:
        cmd_search(args.search, args.list_deriv, args.limit)
        return 0
    if args.from_src:
        cmd_from(args.from_src, args.limit)
        return 0

    if args.check_file:
        p = Path(args.check_file)
        if not p.exists():
            print(f"文件不存在：{p}")
            return 1
        text = p.read_text(encoding="utf-8")
    else:
        text = args.check
    return cmd_check(text, args.min_n, args.top, args.verbose)


if __name__ == "__main__":
    sys.exit(main())

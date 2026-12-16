#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wenyan-authoring :: check_parallel.py

对偶（对仗）辅助检查。

对偶的「工对」需要词性对品 + 结构对举 + 平仄相对，词性判定依赖分词与词性标注，
任何纯规则脚本都只能给「结构性提示」，不能下结论。本脚本的策略是：

  1. 字数 —— 可确定性判定
  2. 五/七言二四六位平仄 —— 仅按**近体律诗对仗联**的要求提示；
     骈文、赋、古体的对偶以词性结构对举为主，平仄相反不是必要条件，
     虚字重出、修辞性复叠也可以成立。
  3. 词性对品 —— 启发式字面类别表，只提示「类别不同」，
     类别不同不等于失工：邻对、宽对、借对皆可能成立。
  4. 节奏 —— 按字数硬切的「2/2/3」只是字面分段，不能判断意义节奏；
     本脚本不再输出「节奏结构一致」这种虚假的确定性结论。

用法:
    python check_parallel.py --a "无边落木萧萧下" --b "不尽长江滚滚来"
    python check_parallel.py --text "..." --pair 3,4
    python check_parallel.py --file poem.txt --all
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from check_verse import db, split_lines, strip_punct  # noqa: E402

# ------------------------------------------------------------ 启发式类别表

# 这些类别表不求完备，只用于「疑似失工」提示；命中即提示人工确认。
CATEGORY = {
    "天文": "日月星辰云雾霞雷电霜雪风雨虹露晖阳阴霄汉斗宿",
    "地理": "山水江河海湖川原野谷岭峰峦洲岸溪泉涧漠塞关城郭",
    "时令": "春夏秋冬朝夕昼夜寒暑岁年节候晓暮昏晦旦晡",
    "器物": "舟船车马剑刀琴瑟觞杯盏烛灯帘幕屏席枕榻栋梁瓦砖",
    "草木": "松柏梅竹兰菊柳桃李杏荷莲草木枝叶根花蕊苔苇",
    "鸟兽": "猿鹤雁鹭燕莺鸦鹊犬马牛羊虎豹龙鱼虫蝶蜂蝉",
    "人事": "君臣父子兄弟妻子友朋宾客师徒农商兵吏僧道士",
    "身体": "头面眉眼耳目口舌心肝胆肠手足骨发鬓须髓",
    "数目": "一二三四五六七八九十百千万双孤单独两半几",
    "颜色": "红白青黄绿紫朱碧翠苍丹素玄黔缁皓",
    "方位": "东西南北上下左右前后中外里表间际畔",
    "虚字": "之乎者也而其以于为与则不无有兮矣焉哉夫且亦乃",
}
CHAR2CAT: dict[str, set[str]] = {}
for _cat, _chars in CATEGORY.items():
    for _c in _chars:
        # 同一字可属多类（如「马」器物/鸟兽、「月」天文/时令）：
        # 只归第一类会把「马／牛」误提示成类别不同
        CHAR2CAT.setdefault(_c, set()).add(_cat)

# 反义 / 同类相对，不视为失工
OPPOSITE_OK = {
    ("无", "有"), ("有", "无"), ("不", "有"), ("无", "不"),
    ("千", "一"), ("万", "一"), ("来", "去"), ("上", "下"),
}


def cat_hint(ch: str) -> set[str]:
    """返回该字所属的字面义类集合（不是词性标注）。"""
    return CHAR2CAT.get(ch, set())


# ------------------------------------------------------------ 检查项

def check_pair(a: str, b: str, strict_tone: bool = True) -> dict:
    a, b = strip_punct(a), strip_punct(b)
    out: dict = {"出句": a, "对句": b, "结论": [], "提示": []}

    # 1. 字数
    if len(a) != len(b):
        out["结论"].append(f"✗ 字数不等：{len(a)} 比 {len(b)}，不成对偶")
        return out
    out["结论"].append(f"✓ 字数相等（各 {len(a)} 字）")

    # 2. 同字相对：近体律诗通常忌，但不是跨体裁的铁律
    dup = sorted(set(a) & set(b))
    if dup:
        out["提示"].append(
            f"同字相对：「{'、'.join(dup)}」出对句重出——近体五七律通常避同字；"
            "骈文、古体、赋中的虚字重出或修辞性复叠可以成立，须看体裁与本意")
    else:
        out["结论"].append("✓ 无同字相对")

    # 3. 平仄相对（仅五/七言、仅近体律诗对仗联的要求）
    regulated_length = strict_tone and len(a) in (5, 7)
    key_pos = [i for i in range(len(a)) if i % 2 == 1] if regulated_length else []
    rows, bad = [], 0
    gradeable_key = 0
    for i in range(len(a)):
        ta, tb = db().tone_of(a[i]), db().tone_of(b[i])
        opp = (ta != tb) if (ta in ("平", "仄") and tb in ("平", "仄")) else None
        if i in key_pos and opp is not None:
            gradeable_key += 1
            if opp is False:
                bad += 1
        rows.append({"位": i + 1, "出": a[i], "对": b[i], "出平仄": ta, "对平仄": tb,
                     "相对": "✓" if opp else ("✗" if opp is False else "?"),
                     "关键": i in key_pos})
    out["逐字平仄"] = rows
    if regulated_length:
        if bad:
            out["提示"].append(
                f"五/七言关键位（二四六）平仄相同 {bad} 处：若这一联是近体律诗的对仗联，"
                "按律诗声律为失对；骈文、古体对偶不以此为准")
        elif gradeable_key < len(key_pos):
            out["结论"].append(
                f"关键位有 {len(key_pos) - gradeable_key} 字为多音/韵书未收，"
                "平仄存疑；其余可判关键位未见相同。这不等于已确认合律，须按字义定音后再核")
        else:
            out["结论"].append("关键位（二四六）平仄相反（仅就所引韵书的常用读音；仅近体律诗联有意义）")
    elif strict_tone:
        out["提示"].append("非五/七言，未按近体律诗的二四六平仄规则判定")

    # 5. 字面义类对品（启发式；不是词性标注）
    mism = []
    for i in range(len(a)):
        ca, cb = cat_hint(a[i]), cat_hint(b[i])
        if ca and cb and ca.isdisjoint(cb):
            if (a[i], b[i]) in OPPOSITE_OK:
                continue
            mism.append(f"第{i+1}字「{a[i]}」({ '/'.join(sorted(ca)) }) 对 「{b[i]}」({ '/'.join(sorted(cb)) })")
    if mism:
        out["提示"].append(
            "字面义类不同（单字义类表，不是词性判断，亦不即失工；邻对、宽对、借对、词性活用均可成立，仅供核对）："
            + "；".join(mism))
    else:
        out["提示"].append(
            "类别表覆盖范围内未见类别不同（覆盖有限：未命中≠工对，命中类别不同≠失工）")

    # 6. 词尾结构（叠字、连绵词）
    tail_a = re.sub(r"(.)\1", r"\1", a[-2:])
    tail_b = re.sub(r"(.)\1", r"\1", b[-2:])
    if len(tail_a) == len(tail_b) == 1 and a[-2:] == a[-1] * 2 and b[-2:] == b[-1] * 2:
        out["提示"].append(
            f"词尾同为叠字（{a[-2:]}／{b[-2:]}）：形式上有对应，是否工对仍须看词性、义类与句法，"
            "不能仅凭叠字断为工整")
    return out


def render(res: dict) -> str:
    out = ["═══ 对偶辅助检查（形式提示，非工对判定） ═══", ""]
    out.append(f"出句：{res['出句']}")
    out.append(f"对句：{res['对句']}")
    out.append("")
    for c in res["结论"]:
        out.append("  " + c)
    if res.get("逐字平仄"):
        out.append("")
        out.append("  位置  " + " ".join(f"{r['位']:>2}" for r in res["逐字平仄"]))
        out.append("  出句  " + "  ".join(r["出"] for r in res["逐字平仄"]))
        out.append("  对句  " + "  ".join(r["对"] for r in res["逐字平仄"]))
        out.append("  平仄  " + "  ".join(
            f"{r['相对']}" for r in res["逐字平仄"]))
        key = [r for r in res["逐字平仄"] if r["关键"]]
        out.append("  关键位：" + "，".join(
            f"{r['出']}{r['出平仄']}／{r['对']}{r['对平仄']} {r['相对']}" for r in key))
    if res.get("提示"):
        out.append("")
        for p in res["提示"]:
            out.append("  ⚠ " + p)
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="对偶（对仗）辅助检查")
    ap.add_argument("--a", help="出句")
    ap.add_argument("--b", help="对句")
    ap.add_argument("--text", help="整篇诗句")
    ap.add_argument("--file", help="从文件读取")
    ap.add_argument("--pair", help="指定句对，如 3,4（与 --text/--file 合用）")
    ap.add_argument("--all", action="store_true", help="检查全部相邻偶数句对（律诗 3-4 / 5-6）")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    results = []
    if args.a and args.b:
        results.append(check_pair(args.a, args.b))
    else:
        raw = args.text or (Path(args.file).read_text(encoding="utf-8") if args.file else "")
        lines = split_lines(raw)
        if args.pair:
            i, j = (int(x) - 1 for x in args.pair.split(","))
            if not (0 <= i < len(lines) and 0 <= j < len(lines)):
                print(f"句对编号超出范围：共 {len(lines)} 句", file=sys.stderr)
                return 2
            results.append(check_pair(lines[i], lines[j]))
        elif args.all:
            # 只按八句律诗的颔联(3-4)／颈联(5-6)位置检查；四句绝句不强求中二联
            if len(lines) < 6:
                print(f"共 {len(lines)} 句：不足六句，未按律诗中二联位置检查。"
                      "可用 --pair 显式指定句对。")
                return 0
            for i, j in ((2, 3), (4, 5)):
                if j < len(lines):
                    results.append(check_pair(lines[i], lines[j]))
        else:
            for i in range(0, len(lines) - 1, 2):
                results.append(check_pair(lines[i], lines[i + 1]))

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(render(r))
            print()
    return 0


if __name__ == "__main__":
    sys.exit(main())

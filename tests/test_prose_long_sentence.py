# -*- coding: utf-8 -*-
"""边界测试：check_prose.py 的长句「提示」判据。

判据是「最长无标点连续串 > 24 字」，不是「去标点后总字数 > 20」。
长句只属「可商提示」，不是欧化判决，更不是硬伤。
本测试验证三个层次：
  1. 无标点长串：20/23 字不报，25/30 字报
  2. 正常骈句（有逗号）：即使总长超 20 也不报
  3. 真古文整篇：玄鸟赋应零长句硬伤
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "scripts" / "check_prose.py"


def run(text):
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--text", text, "--json"],
        capture_output=True, text=True, encoding="utf-8",
    )
    if r.returncode != 0:
        return None
    try:
        d = json.loads(r.stdout)
    except json.JSONDecodeError:
        return None
    return sum(1 for x in d.get("提示", []) if x.get("类型", "").startswith("长句"))


CASES = [
    ("20字无停顿", "一二三四五六七八九十一二三四五六七八九十", False),
    ("23字无停顿", "一二三四五六七八九十一二三四五六七八九十一二三", False),
    ("25字无停顿", "一二三四五六七八九十一二三四五六七八九十一二三四五", True),
    ("30字无停顿", "一二三四五六七八九十一二三四五六七八九十一二三四五六七八九十一二三四五六七八九十", True),
    ("骈句8字", "先天下之忧而忧，后天下之乐而乐。", False),
    ("骈句10字", "受任于败军之际，奉命于危难之间。", False),
    ("骈句12字", "若夫淫雨霏霏连月不开，阴风怒号浊浪排空。", False),
    ("骈句超长但分段", "客顾群燕而长喟曰，昔有玄鸟，翦玉披霜，导百禽而顺候，课衔泥以营巢。", False),
    ("一句真超长", "客顾群燕而长喟曰昔有玄鸟翦玉披霜导百禽而顺候课衔泥以营巢定生民于阡陌驱氛厉于遐疆悲岁律之相遒感画栋之空凉音吐之间松风相和", True),
]


def main() -> int:
    ok = bad = 0
    for name, text, expect in CASES:
        n = run(text)
        passed = (n is not None) and ((n > 0) == expect)
        print(f"  {'✓' if passed else '✗'} {name:14} 报={n}  期望={'报' if expect else '不报'}")
        ok, bad = (ok + 1, bad) if passed else (ok, bad + 1)

    print(f"\n通过 {ok} / 失败 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())

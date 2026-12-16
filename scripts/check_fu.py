#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wenyan-authoring :: check_fu.py

辞赋与骈文的用韵**查询**工具（不是判定工具）。

**为什么不是判定工具**：赋体的韵例由作者决定——一段内哪几句入韵、
在哪句换韵，是行文安排，不是标点能推断出来的。任何「自动判出韵」
都只能产出噪音：玄鸟赋实测，把段内每个分句末字都当韵脚，会得到
128 处「出韵」，而那 128 处绝大多数是正常的散句。

所以本脚本只做三件事，把判断留给人：
  1. **列出**每段各分句的末字，并区分句末（◆）与逗号/顿号/冒号处（·）
  2. **按候选字分组**：实字候选中彼此同韵者归为一组，供作者核对
  3. **提示**可能呼应的韵部，但不判哪句押韵、不判出韵、不判换韵位置

写法参考：写赋时先写完，再用本工具看自己的韵例落在哪几组，
确认「本来想押的那组字确实同韵」即可。

用法:
    python check_fu.py --file 赋.txt
    python check_fu.py --file 赋.txt --rhyme pingshui
    python check_fu.py --file 赋.txt --json
    python check_fu.py --text "……"
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_verse import RhymeDB  # noqa: E402

_TRAIL = "，。！？；：、,.;:!?\"'“”‘’（）()《》〈〉「」『』…—　 \t"
_RE_SENT_END = re.compile(r"[。！？；!?;]")

# 句末语气词与常见虚词：列出但不作韵脚候选（赋体以实字押韵）
_STOPWORD_END = set("之乎者也矣焉哉耳尔兮其以而于与为则乃且若所")

# 引语标记：出现在分句末尾时是「曰／云／言」在领起下文，不是韵脚
_SPEECH_MARK = set("曰云言问告谓")

# 标题行特征：整段被书名号包住，或极短（≤6 字）且以「赋／序／引／颂／铭／赞」收尾
_RE_TITLE = re.compile(r"^[《〈【\[]?[\u4e00-\u9fff]{1,12}(赋|序|引|颂|铭|赞|碑|诔|祭文|书|论|说|记)[》〉】\]]?$")


def split_paragraphs(text: str) -> list[str]:
    """按空行分段；无空行时按句号每 4 句为一段。标题段直接丢弃。"""
    raw = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(raw) > 1:
        # 只认首个非空段为标题（《玄鸟赋》/「玄鸟赋」/Markdown 标题），
        # 不把正文中恰好以「记、说、论」收尾的短段误删
        if raw and _is_title(raw[0]):
            raw = raw[1:]
        return raw
    sents = [s for s in _RE_SENT_END.split(text) if s.strip()]
    if len(sents) <= 4:
        s = text.strip()
        return [] if (not s or _is_title(s)) else [s]
    return ["，".join(sents[i:i + 4]) + "。" for i in range(0, len(sents), 4)]


def _is_title(p: str) -> bool:
    """判断是否为标题段（「《玄鸟赋》」这类）。"""
    t = p.strip().strip(_TRAIL).strip()
    if t.startswith("#"):
        return True
    if re.fullmatch(r"[《〈【\[].{1,20}[》〉】\]]", t):
        return True
    return bool(re.fullmatch(r"[\u4e00-\u9fff]{1,10}(赋|序|引|颂|铭|赞|碑|诔|祭文|书|论|说|记)", t))


def strip_head(p: str) -> str:
    lines = [ln for ln in p.splitlines() if ln.strip()]
    keep = [ln for ln in lines if not ln.lstrip().startswith(("《", "#"))]
    return "".join(keep) if keep else p


def ends_of(p: str) -> list[tuple[str, str, bool]]:
    """返回 [(末字, 所在小句, 是否句末)]。

    - 句末（。！？；）标记 True —— 韵脚**候选位**（不是「确定的韵脚」）
    - 逗号、顿号、冒号分句末字标记 False —— 骈偶对位处，可能是也可能不是
    注意：赋的骈句常在逗号处押韵（两句一韵、隔句韵），故二者都要列出。
    """
    body = strip_head(p)
    out: list[tuple[str, str, bool]] = []
    for sent in _RE_SENT_END.split(body):
        sent = sent.strip().strip(_TRAIL)
        if not sent:
            continue
        parts = [x.strip().strip(_TRAIL) for x in re.split(r"[，、,：:]", sent)]
        parts = [x for x in parts if x]
        for i, t in enumerate(parts):
            m = re.search(r"([\u4e00-\u9fff])$", t)
            if m:
                out.append((m.group(1), t, i == len(parts) - 1))
    return out


def rhyme_groups(chars: list[str], db: RhymeDB, mode: str) -> list[dict]:
    """把末字按其韵部归属分组（一个字可入多组，因多音字多归属）。"""
    tally: collections.Counter = collections.Counter()
    for ch in chars:
        if mode == "pingshui":
            bus = db.char2ps.get(ch, [])
        else:
            bus = db.char2cl.get(ch, [])
        for b in set(bus):
            tally[b] += 1
    groups = []
    for bu, n in tally.most_common():
        members = [c for c in chars
                   if bu in (db.char2ps.get(c, []) if mode == "pingshui"
                             else db.char2cl.get(c, []))]
        groups.append({"韵部": bu, "字数": n, "字": members})
    return groups


def check(text: str, mode: str = "cilin") -> dict:
    db = RhymeDB()
    paras = split_paragraphs(text)
    rows = []
    for i, p in enumerate(paras, 1):
        entries = ends_of(p)
        if not entries:
            continue
        sent_end_chars = [c for c, _t, se in entries if se]
        all_chars = [c for c, _t, _se in entries]
        # 候选：全部实字分句末（含逗号处——骈赋多在逗号处押脚），去重保序
        real = list(dict.fromkeys(
            c for c in all_chars
            if c not in _STOPWORD_END and c not in _SPEECH_MARK))
        rows.append({
            "段": i,
            "句末字": sent_end_chars,
            "全部末字": all_chars,
            "实字韵脚候选": real,
            "是否句末": " | ".join(
                f"{c}{'◆' if se else '·'}" for c, _t, se in entries),
            "韵部分组": rhyme_groups(real, db, mode),
        })
    return {"基准": mode, "段数": len(rows), "段": rows}


def render(res: dict) -> str:
    out = [f"═══ 辞赋用韵查询 ── 基准 {res['基准']} ── 共 {res['段数']} 段 ═══", "",
           "标记：◆ = 句末（韵脚候选）　· = 逗号/顿号/冒号处（骈偶对位，亦可能是韵脚）", ""]
    for r in res["段"]:
        out.append(f"── 段{r['段']} ──")
        out.append(f"  句末字：{' '.join(r['句末字']) or '—'}")
        out.append(f"  实字候选（去重）：{' '.join(r['实字韵脚候选']) or '—'}")
        gs = [g for g in r["韵部分组"] if g["字数"] >= 2]
        if gs:
            out.append("  同韵组（≥2 个不同实字，仅示这批字同属一韵部；不代表它们都入韵）：")
            for g in gs[:6]:
                out.append(f"    {g['韵部']}（{g['字数']}）：{' '.join(g['字'])}")
        else:
            out.append("  同韵组：无（该段无两字以上同韵）")
        out.append("")

    out.append("── 怎么用 ──")
    out.append("· 赋体用韵随时代、体类（骚赋、大赋、骈赋、文赋）而异；本工具不判哪句入韵、")
    out.append("  不判换韵位置、不判出韵，只列字面归属。")
    out.append("· 先自己想好韵例，再看「同韵组」是否支持；同组有不想押在一起的字，")
    out.append("  可能是邻韵通押或仅偶然同部，须以该体韵例核之。")
    out.append("· 句末实字只是一类候选；骈赋两句一韵时韵脚常落在逗号处，请在「是否句末」栏自辨。")
    out.append("· 平仄声调可参考分组归属，但本表未按声调细分；平仄通押、换韵以具体赋体与时代为准。")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="辞赋与骈文的用韵查询")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--text")
    g.add_argument("--file")
    ap.add_argument("--rhyme", default="cilin", choices=["cilin", "pingshui"])
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if a.file:
        p = Path(a.file)
        if not p.exists():
            print(f"文件不存在：{p}", file=sys.stderr)
            return 2
        text = p.read_text(encoding="utf-8", errors="replace")
    else:
        text = a.text

    if not text.strip():
        print("输入为空。", file=sys.stderr)
        return 2

    res = check(text, mode=a.rhyme)
    print(json.dumps(res, ensure_ascii=False, indent=2) if a.json else render(res))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

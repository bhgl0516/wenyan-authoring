#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""经部 TXT → EPUB。

切分策略：**逐本显式声明体例**。
─────────────────────────────────────────────
教训：起初想写一个通用启发式识别切分点，在 21 本书上调了四轮
（目录二次出现 → 归一化前缀 → 正文落点 → 最长紧凑块），
每轮都能修好几本，同时弄坏另外几本。根因是这批书的体例差异
远大于共性：

  礼记      正文标题作《礼记曲礼》（书名+篇名合体）
  尚书正义  目录与正文用同一套「卷N 篇名」，正文不重复标注
  尔雅注疏  标题带 ● 符号（●卷一·序）
  尔雅      标题目录与正文都写「释训第三」，标题夹空行
  说文解字  无章节，是「编号: N 部 字 音 释义」表格式
  春秋左传  标题写作「隐公（元年～十一年）」，正文处无括注

体例不齐时，**声明比推断可靠**。所以这里给每本书写明用哪个规则，
规则本身仍写在代码里（可复用），但绑定关系是显式的。

用法
────
    python scripts/build_classics_epub.py --src "<阅读文库目录>\\02_十三经"
    python scripts/build_classics_epub.py --src DIR --audit     # 只报章数，不写文件
"""
from __future__ import annotations

import argparse
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from epub import Epub  # noqa: E402

# ══════════════════════════════════════════════════════════════
#  切分规则（每个规则是一个函数：lines → [(章名, 段落)])
# ══════════════════════════════════════════════════════════════

_RE_INDENT = re.compile(r"^[\u3000\s]+")
_RE_CIRCLE = re.compile(r"^[○◎]\s*(.+)$")
_RE_DOTVOL = re.compile(r"^[●◆]\s*(卷[一二三四五六七八九十百上中下]\S*)\s*$")
_RE_VOL = re.compile(r"^(卷[一二三四五六七八九十百]+)\s*(.*)$")
_RE_SHUOWEN = re.compile(r"^编号:\s*\d+\s+(\S+?部)\s")
_RE_PUNCT = re.compile(r"[，。；：、！？]")
_RE_ORDINAL_PAT = (
    r"^(?:\S{1,12}?)"
    r"(?:第[一二三四五六七八九十百]+|上经|下经|上|中|下)$"
)


def _norm(s: str) -> str:
    """归一化：去所有空白与全角空格，并把异体「巻」统一为「卷」。

    六臣注文选正文用「文选巻一」、总目用「文选卷一」—— 不统一会切出
    两个同名章（「文选巻一」与「文选卷一」）。
    """
    return re.sub(r"[\s\u3000]+", "", s).replace("巻", "卷")


def _denorm(lines: list[str]) -> list[str]:
    return [_RE_INDENT.sub("", ln) for ln in lines]


# 句末标点（零宽分割，保留标点在各段末尾）
_RE_SENT_END = re.compile(r"(?<=[。！？；])")


def _wrap_long_lines(norm: list[str], width: int = 1000) -> list[str]:
    """把超长行按句末标点折成多行。

    殆知阁相当一部分 txt 是「一行 = 一整卷」：汉书陈胜项籍传一行
    11,070 字，最长 17,490 字；三国志最长 12,097 字；六臣注文选
    最长 15,495 字。全库 27 个文件有 >1500 字的长行。

    不折行的两个后果：①EPUB 里整卷是一个巨型段落，无法阅读；
    ②_split_oversized 按**行数**切分，一行 11,070 字仍算 1 行，
    400 行阈值永不触发，超长章原样输出。
    """
    if not any(len(s) > width for s in norm):
        return norm
    out: list[str] = []
    for s in norm:
        if len(s) <= width:
            out.append(s)
            continue
        buf = ""
        for part in _RE_SENT_END.split(s):
            if not part:
                continue
            if buf and len(buf) + len(part) > width:
                out.append(buf)
                buf = part
            else:
                buf += part
        if buf:
            out.append(buf)
    return out


def load_lines(p: Path) -> list[str]:
    return [ln.rstrip() for ln in
            p.read_text(encoding="utf-8", errors="replace").splitlines()]


# ── 规则 0：不切（整本一章）─────────────────────────────────
def rule_whole(lines: list[str]) -> list[tuple[str, list[str]]]:
    return [("全文", [s for s in _wrap_long_lines(_denorm(lines)) if s.strip()])]


# ── 规则 1：说文解字式（编号: N 部 …）──────────────────────
def rule_shuowen(lines: list[str]) -> list[tuple[str, list[str]]]:
    norm = _wrap_long_lines(_denorm(lines))
    out: list[tuple[str, list[str]]] = []
    cur, body = None, []
    for s in norm:
        m = _RE_SHUOWEN.match(s)
        if m:
            dept = m.group(1)
            if cur != dept:
                if cur is not None and body:
                    out.append((cur, body))
                cur, body = dept, []
            body.append(s)
        elif cur is not None and s.strip():
            body.append(s)
    if cur is not None and body:
        out.append((cur, body))
    return out


# ── 规则 2：标题夹空行（前后皆空行）───────────────────────
def rule_blank_flanked(lines: list[str],
                       extra_ok=None) -> list[tuple[str, list[str]]]:
    """标题行的前后都是空行，且自身短、无句读。"""
    norm = _wrap_long_lines(_denorm(lines))
    n = len(norm)

    def is_head(i: int) -> bool:
        s = norm[i].strip()
        if not (2 <= len(s) <= 20) or _RE_PUNCT.search(s):
            return False
        if not (i == 0 or not norm[i - 1].strip()):
            return False
        if not (i == n - 1 or not norm[i + 1].strip()):
            return False
        # 排除纯数字行与明显的数据行
        if s.isdigit() or s.startswith("编号"):
            return False
        return extra_ok(s) if extra_ok else True

    return _collect(norm, is_head)


# ── 规则 3：●卷次式（●卷一·序 / ●卷上）───────────────────
def rule_dot_volume(lines: list[str]) -> list[tuple[str, list[str]]]:
    norm = _wrap_long_lines(_denorm(lines))
    idx = [i for i, s in enumerate(norm) if _RE_DOTVOL.match(s)]
    if not idx:
        return rule_whole(lines)
    heads = {i: _RE_DOTVOL.match(norm[i]).group(1) for i in idx}
    return _split_at(norm, heads)


# ── 规则 4：卷N 独立行式（目录块 + 正文同套卷名）──────────
def rule_volume_runs(lines: list[str]) -> list[tuple[str, list[str]]]:
    """目录块紧凑（间距≤4），正文卷名间距大。

    取**第一段**紧凑块为目录；其紧后一项起为正文。
    （教训：取「最长紧凑块」会被正文中某段密集卷名挤掉。）
    """
    norm = _wrap_long_lines(_denorm(lines))
    idx = [i for i, s in enumerate(norm) if _RE_VOL.match(s) and len(s) <= 24]
    if len(idx) < 3:
        return rule_whole(lines)

    TIGHT = 4
    first_run_end = 0
    for k in range(len(idx) - 1):
        if idx[k + 1] - idx[k] > TIGHT:
            first_run_end = k
            break
    else:
        first_run_end = len(idx) - 1

    body = idx[first_run_end + 1:]
    if len(body) < 3:
        body = idx            # 没有明显目录块，全是正文卷名
    heads = {i: _norm(norm[i]) for i in body}
    return _split_at(norm, heads)


# ── 规则 5：○ 章名式（孝经）───────────────────────────────
def rule_circle(lines: list[str]) -> list[tuple[str, list[str]]]:
    norm = _wrap_long_lines(_denorm(lines))
    idx = [i for i, s in enumerate(norm) if _RE_CIRCLE.match(s)]
    if len(idx) < 3:
        return rule_volume_runs(lines)
    heads = {i: _RE_CIRCLE.match(norm[i]).group(1).strip() for i in idx}
    return _split_at(norm, heads)


# ── 规则 6：目录名嵌入正文标题（礼记式《书名+篇名》）──────
def rule_toc_embedded(lines: list[str]) -> list[tuple[str, list[str]]]:
    """目录区给出篇名，正文标题把篇名嵌在更长的标题行里
    （《礼记曲礼》／曲礼上）。判据是「包含」而非「相等」。"""
    norm = _wrap_long_lines(_denorm(lines))
    n = len(norm)
    half = n // 5

    def strip_paren(s: str) -> str:
        return re.sub(r"[（(][^）)]*[）)]\s*$", "", s).strip()

    toc: list[str] = []
    for s in norm[:600]:
        if 0 < len(s) <= 24 and not _RE_PUNCT.search(s):
            k = _norm(strip_paren(s))
            if k:
                toc.append(k)

    cand: dict[int, str] = {}
    for k in toc:
        if len(k) < 2:
            continue
        for j in range(half, n):
            nj = _norm(norm[j])
            if not nj:
                continue
            if nj == k or (k in nj and len(nj) <= len(k) + 6):
                if j not in cand:
                    cand[j] = k
                break
    if len(cand) < 3:
        return rule_whole(lines)
    return _split_at(norm, cand)


# ── 规则 7：句首章名 + 前后空行（春秋左传式「隐公」）──────
def rule_duke(lines: list[str]) -> list[tuple[str, list[str]]]:
    """春秋体例：正文以「隐公」「桓公」等起新章，前一行是空行。"""
    norm = _wrap_long_lines(_denorm(lines))
    pat = re.compile(r"^(隐公|桓公|庄公|闵公|僖公|文公|宣公|成公|襄公|昭公|定公|哀公)")
    idx = [i for i, s in enumerate(norm) if pat.match(s) and len(s) <= 22]
    if len(idx) < 5:
        return rule_toc_embedded(lines)
    heads = {i: _norm(norm[i]) for i in idx}
    return _split_at(norm, heads)


# ── 规则 8：篇名+序号式（释训第三 / 乡射礼第五）───────────
_RE_ORDINAL = re.compile(
    r"^(?:\S{1,12}?)"
    r"(?:第[一二三四五六七八九十百]+|上|中|下|上经|下经)$"
)


# ── 规则 9：诗经式「国风 周南 关雎」────────────────────────
_RE_SHIJING = re.compile(r"^(国风|小雅|大雅|周颂|鲁颂|商颂)\s+\S+")


def rule_shijing(lines: list[str]) -> list[tuple[str, list[str]]]:
    """诗经白文体例：篇名行形如「国风 周南 关雎」。

    坑：文件开头有一整份**篇名目录**（1970 行中前 300 行），
    与正文的篇名行完全同形。判据是「该行**后**是否紧跟正文」
    ——目录里篇名行彼此相邻，正文里篇名行后面是诗句。
    """
    norm = _wrap_long_lines(_denorm(lines))
    hits = [i for i, s in enumerate(norm) if _RE_SHIJING.match(s.strip())]
    if len(hits) < 5:
        return rule_whole(lines)

    # 正文篇名行：其后 1~2 行内出现带句读的诗句
    body: dict[int, str] = {}
    for i in hits:
        nxt = [norm[j].strip() for j in range(i + 1, min(i + 3, len(norm)))
               if norm[j].strip()]
        if nxt and _RE_PUNCT.search(nxt[0]):
            body[i] = _norm(norm[i])

    if len(body) < 5:
        # 退路：目录/正文分界 = 最后一个「篇名行连续段」的末尾
        #       （目录里篇名行行距 ≤1）
        last_tight = hits[0]
        for k in range(len(hits) - 1):
            if hits[k + 1] - hits[k] <= 2:
                last_tight = hits[k + 1]
        body = {i: _norm(norm[i]) for i in hits if i > last_tight}
        if len(body) < 5:
            return rule_whole(lines)
    return _split_at(norm, body)


# ── 规则 10：●章名式（论语注疏：●卷二十 尧曰第二十）────
_RE_BULLET = re.compile(r"^[●◆]\s*(.+)$")


def rule_bullet_head(lines: list[str]) -> list[tuple[str, list[str]]]:
    """● 起首的标题行。与 rule_dot_volume 的区别：不强求「卷N」形，
    允许 ●章名 / ●卷N 篇名 / ●（序） 混杂。"""
    norm = _wrap_long_lines(_denorm(lines))
    idx = [i for i, s in enumerate(norm) if _RE_BULLET.match(s.strip())]
    if len(idx) < 3:
        return rule_whole(lines)
    heads = {i: _RE_BULLET.match(norm[i].strip()).group(1).strip() for i in idx}
    return _split_at(norm, heads)


# ── 规则 11：卷N 标题行（全角缩进，正文与目录同套）────────
def rule_vol_head(lines: list[str]) -> list[tuple[str, list[str]]]:
    """周易正义式：标题行「上经乾传卷一」形如 描述+卷N。

    坑 1：文件 3~13 行是目录块，14 行起正文。目录里标题行**彼此相邻**，
          正文里标题后跟正文 —— 用「后一行是否仍形如标题」区分。
    坑 2：目录块最后一个标题（「杂卦卷十一」）后面紧跟 14 行「《周易正义》
          注魏·王弼等疏唐·孔颖达」，它不是标题也不是正文，会把目录末项
          误判成正文首章。所以要求后一行「既不是标题、也不是书名行」。
    """
    norm = _wrap_long_lines(_denorm(lines))
    pat = re.compile(r"^\S{0,10}卷[一二三四五六七八九十]+$")
    book = re.compile(r"^《.+》$")
    hits = [i for i, s in enumerate(norm) if pat.match(s.strip())]
    if len(hits) < 3:
        return rule_volume_runs(lines)

    # 正文锚点 = 「连续两行同题标题」的第二行。
    # 目录块（本文件 2~12 行）里标题各不相同，不会构成同题对；
    # 正文每卷固定写作 「标题 / 标题 / 正文」，必然构成同题对。
    body: dict[int, str] = {}
    for k in range(len(hits) - 1):
        a, b = hits[k], hits[k + 1]
        if b == a + 1 and _norm(norm[a]) == _norm(norm[b]):
            body[b] = _norm(norm[b])

    if len(body) < 3:
        # 退路：后一行是正文（非标题、非书名行）
        def is_content(i: int) -> bool:
            if i >= len(norm):
                return False
            s = norm[i].strip()
            return bool(s) and not pat.match(s) and not book.match(s)
        body = {i: _norm(norm[i]) for i in hits if is_content(i + 1)}
        if len(body) < 3:
            return rule_volume_runs(lines)
    return _split_at(norm, body)


# ── 规则 12：空行分段式（大学/中庸：短篇，无篇题，空白分隔）──
def rule_blank_para(lines: list[str]) -> list[tuple[str, list[str]]]:
    """短篇无章节标记时的处理：每个空行分隔的段落算一段。

    大学 16 段、中庸 39 段，正好是朱熹章句的自然段落单位。
    强行按「所謂…」切会把《詩》云引文段切碎，不如原样分段。

    坑：文件头 1~3 行是书名与分隔线，5 行有【大學】标题 —— 把
    「【…】」行当首段名，其余段编号。
    """
    norm = _wrap_long_lines(_denorm(lines))
    blocks: list[list[str]] = []
    cur: list[str] = []
    for s in norm:
        if s.strip():
            cur.append(s.strip())
        else:
            if cur:
                blocks.append(cur)
                cur = []
    if cur:
        blocks.append(cur)
    if not blocks:
        return rule_whole(lines)

    # 首块若是【书】名，作章名；否则丢弃页眉噪声
    out: list[tuple[str, list[str]]] = []
    start = 0
    title = ""
    first = " ".join(blocks[0])
    m = re.match(r"^【(.+?)】\s*(.*)$", first)
    if m:
        title = m.group(1)
        rest = m.group(2).strip()
        if rest:
            out.append((title, [rest]))
        start = 1
    for k, b in enumerate(blocks[start:], 1):
        out.append((f"{title}·第{k}段" if title else f"第{k}段", b))
    return out


# ── 规则 13：整卷行式（六臣注文选：标题全角缩进+卷N）────────
def rule_juan_line(lines: list[str]) -> list[tuple[str, list[str]]]:
    """六臣注文选：`　　文选巻一　　　　　…` 卷名在行首，行内有其他内容。

    与 rule_volume_runs 的区别：标题行不独立，后面直接跟编者信息。
    判据是行首「（书名）巻N」，取行首到卷号为止作章名。
    """
    norm = _wrap_long_lines(_denorm(lines))
    pat = re.compile(r"^\S{0,6}(?:巻|卷)[一二三四五六七八九十百]+")
    idx = [i for i, s in enumerate(norm) if pat.match(s.strip())]
    if len(idx) < 3:
        return rule_whole(lines)

    # 若命中过于密集（前 40 行内 >3 个，多半是总目），丢弃前半。
    # 本文件 5~20 行有六臣总目，正文从「文选巻一」起。
    if len(idx) > 3 and idx[3] - idx[0] < 40:
        # 找「其后紧邻行是正文（长行）」的那个起点
        cand = [i for i in idx if i + 1 < len(norm)
                and len(norm[i + 1].strip()) > 8
                and not pat.match(norm[i + 1].strip())]
        if len(cand) >= 3:
            idx = cand

    heads = {i: _norm(norm[i][:12]) for i in idx}
    return _split_at(norm, heads, min_body=3)


# ── 规则 14：卷名粘作者式（东汉文纪：巻一…编光武皇帝）────
def rule_juan_sticky(lines: list[str]) -> list[tuple[str, list[str]]]:
    """东汉文纪：`　　东汉文纪巻一　　　　　明　梅鼎祚　编光武皇帝…`

    章名取到「巻N」为止；后面粘的作者/帝号不并入章名，避免目录过长。
    另需滤掉行内的「巻N」引用（正文里会出现「巻二十」等）。
    判据：行首即书名+巻N，且行前为空行。
    """
    norm = _wrap_long_lines(_denorm(lines))
    pat = re.compile(r"^\S{2,8}(?:巻|卷)[一二三四五六七八九十百]+")
    idx = [i for i, s in enumerate(norm)
           if pat.match(s.strip())
           and (i == 0 or not norm[i - 1].strip())]
    if len(idx) < 3:
        return rule_whole(lines)

    heads: dict[int, str] = {}
    for i in idx:
        s = norm[i].strip()
        m = pat.match(s)
        heads[i] = _norm(m.group(0)) if m else _norm(s[:12])
    return _split_at(norm, heads)


# ── 规则 15：卷N独立行 + ○文体 + 【篇名】(作者)（六朝文絜）──
def rule_juan_poem(lines: list[str]) -> list[tuple[str, list[str]]]:
    """六朝文絜体例：
        　　卷一
        　　○赋
        　　【芜城赋】(宋鲍照)
    三层结构。EPUB 用「卷N·篇名」作章名最便于导航。
    """
    norm = _wrap_long_lines(_denorm(lines))
    juan = re.compile(r"^(?:巻|卷)[一二三四五六七八九十百]+$")
    genre = re.compile(r"^[○◎]\s*(\S+)$")
    piece = re.compile(r"^【(.+?)】\s*(.*)$")

    jidx = [i for i, s in enumerate(norm) if juan.match(s.strip())]
    pidx = [i for i, s in enumerate(norm) if piece.match(s.strip())]
    if len(pidx) < 3:
        return rule_whole(lines)

    # 用篇名作锚点，章名附加所属卷
    def vol_of(i: int) -> str:
        v = ""
        for j in jidx:
            if j < i:
                v = _norm(norm[j])
            else:
                break
        return v

    heads: dict[int, str] = {}
    for i in pidx:
        m = piece.match(norm[i].strip())
        name = _norm(m.group(1)) if m else _norm(norm[i])
        v = vol_of(i)
        heads[i] = f"{v}·{name}" if v else name
    if len(heads) < 3:
        return rule_whole(lines)
    return _split_at(norm, heads)


def rule_ordinal(lines: list[str]) -> list[tuple[str, list[str]]]:
    norm = _wrap_long_lines(_denorm(lines))
    idx = [i for i, s in enumerate(norm)
           if _RE_ORDINAL.match(s) and 2 <= len(s) <= 16 and not _RE_PUNCT.search(s)]
    if len(idx) < 3:
        return rule_whole(lines)
    heads = {i: _norm(norm[i]) for i in idx}
    return _split_at(norm, heads)


def _collect(norm: list[str], is_head) -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = []
    cur, body = None, []
    for i, s in enumerate(norm):
        if is_head(i):
            if cur is not None and any(x.strip() for x in body):
                out.append((cur, body))
            cur, body = s.strip(), []
        else:
            if cur is None:
                cur = "卷首"
            if s.strip():
                body.append(s)
    if cur is not None and any(x.strip() for x in body):
        out.append((cur, body))
    return [(n, b) for n, b in out if b]


_VOL_BOOK = r"(?:后汉书|前汉书|汉书|史记|三国志|国语|战国策)"
# 卷号（一..九十九、一百..一百三十）。顺序要紧：长式在前，否则
# 「卷一百三十」被短式的「一」抢先匹配，补空格补成「卷一 百三十…」。
# 也不能简单用 [一二三四五六七八九十]+ —— 「卷一五帝本纪第一」会被
# 整串吃掉成「卷一五 帝本纪第一」（史记实测）。
_NUM_CN = (r"(?:一百[一二三四五六七八九十]?十?[一二三四五六七八九]?"
           r"|十[一二三四五六七八九]?"
           r"|[一二三四五六七八九]十[一二三四五六七八九]?"
           r"|[一二三四五六七八九])")
_RE_VOL_HEAD = re.compile(rf"^((?:{_VOL_BOOK})?卷{_NUM_CN}[上下]?)")


def _squeeze(s: str) -> str:
    """压空白为单空格、保留分字，并统一异体「巻」。

    章名不能直接走 _norm（去全部空白）：史记正文写「卷一 五帝本纪第一」，
    _norm 后成「卷一五帝本纪第一」，卷号与篇名粘连，目录难读。
    """
    return re.sub(r"[\s\u3000]+", " ", s.strip()).replace("巻", "卷")


def _head_display(name: str) -> str:
    """章名美化：卷号后缺空格的补一个。

    汉书传的部分写「卷三十一陈胜项籍传第一」（正文无空格），纪的部分
    写「卷一上  高帝纪第一上」（两个空格）。_squeeze 已把后者压成一个，
    前者由这里补。不复原原文件的不定量空格。

    不能用纯正则 `(?=\\S)` 判断：对「卷一上 高帝纪第一上」，`[上下]?`
    吃掉「上」后紧随的是空格，lookahead 失败 → 回溯成不吃「上」，
    于是补出一个错位的「卷一 上 高帝纪第一上」。必须先把「卷号+上下」
    整段切出，再看剩余部分首字符是不是空白。
    """
    m = re.match(rf"^((?:{_VOL_BOOK})?卷{_NUM_CN}[上下]?)", name)
    if not m:
        return name
    head = m.group(1)
    rest = name[len(head):]
    if not rest or rest[0] in " \u3000":
        return name
    return head + " " + rest


def _split_at(norm: list[str], heads: dict[int, str],
              min_body: int = 0,
              keep_head: bool = False) -> list[tuple[str, list[str]]]:
    """按 heads（行号 → 章名）切分为 (章名, 正文行) 列表。

    min_body：章正文行数低于此值时丢弃该章头（并入下一章）。用于清除
    残留的目录行 —— 六臣注文选行91 有一行孤立的「文选卷一」目录残迹，
    紧跟其后行93 才是正文卷名「文选巻二」，不清理就会切出空章。

    keep_head：保留首个 heads 之前的内容作「卷首」章。默认丢弃，因为
    多数书的卷首是书名页与目录，EPUB 已有 nav 目录，重复无用。但史部
    不同：三国志卷首的四库提要、后汉书的志目录（「志第一 律历上」…
    共 33 行）本身可读，丢了等于删内容（实测三国志丢 3,125 字）。
    """
    if not heads:
        return []
    res: list[tuple[str, list[str]]] = []
    cur: str | None = "卷首" if keep_head else None
    body: list[str] = []
    for i in range(0 if keep_head else min(heads), len(norm)):
        if i in heads:
            if cur is not None and any(x.strip() for x in body):
                res.append((cur, body))
            cur, body = _head_display(heads[i]), []
        else:
            if cur is None:
                cur = "卷首"
            body.append(norm[i])
    if cur is not None and any(x.strip() for x in body):
        res.append((cur, body))
    cleaned = [(n, [x for x in b if x.strip()]) for n, b in res
               if any(x.strip() for x in b)]
    if min_body > 0:
        kept: list[tuple[str, list[str]]] = []
        for n, b in cleaned:
            if kept and len(b) < min_body:
                # 空章头（目录残迹）→ 丢弃，正文并回上一章末尾
                kept[-1] = (kept[-1][0], kept[-1][1] + b)
            else:
                kept.append((n, b))
        cleaned = kept
    return cleaned


# ══════════════════════════════════════════════════════════════
#  显式体例声明表
#  键：相对 --src 的路径（Windows 分隔符 / 或 \ 均可）
#  值：切分规则
# ══════════════════════════════════════════════════════════════

RULES: dict[str, object] = {}   # 见文件末尾 `_register_rules()`


# ── 规则 16：卷头 + 【题】作者 条目式（全唐诗/全宋词）────
_RE_ITEM = re.compile(r"^【(?P<t>.+?)】[\u3000\s]+(?P<a>.+)$")


def _clean_author(a: str) -> str:
    """清理作者名：去掉尾部粘连的序号/空格（「刘镇2」→「刘镇」）。"""
    a = a.strip()
    a = re.sub(r"[\s\u3000]+", "", a)
    return re.sub(r"\d+$", "", a)


def _item_runs(norm: list[str]) -> list[tuple[str, int, int]]:
    """把条目按「作者连续」聚合为块，返回 [(作者, 起始行, 结束行)]。"""
    runs: list[tuple[str, int, int]] = []
    last: str | None = None
    start = 0
    for i, s in enumerate(norm):
        m = _RE_ITEM.match(s.strip())
        if not m:
            continue
        a = m.group("a").strip()
        a = _clean_author(a)
        if a != last:
            if last is not None:
                runs.append((last, start, i))
            last, start = a, i
    if last is not None:
        runs.append((last, start, len(norm)))
    return runs


def _split_oversized(sections: list[tuple[str, list[str]]],
                     max_lines: int = 400) -> list[tuple[str, list[str]]]:
    """超长章二次切分：按空行块累积到 max_lines 附近断开。

    触发场景：原文缺作者/篇名标记的长段（如全上古三代文·卷十六的谶纬文本，
    2504 行无作者行）。这类内容无法靠标题识别，只能按体量均分。
    """
    out: list[tuple[str, list[str]]] = []
    for name, body in sections:
        if sum(1 for x in body if x.strip()) <= max_lines:
            out.append((name, body))
            continue
        # 按空行分块，累积到 max_lines 断开；若无空行则按行数硬切
        chunks: list[list[str]] = []
        cur: list[str] = []
        cnt = 0
        for s in body:
            cur.append(s)
            if s.strip():
                cnt += 1
            if cnt >= max_lines and not s.strip():
                chunks.append(cur)
                cur, cnt = [], 0
        if cur:
            chunks.append(cur)
        # 仍超长（原文无空行）→ 纯按行数硬切，保留行序
        final: list[list[str]] = []
        for c in chunks:
            if sum(1 for x in c if x.strip()) <= max_lines:
                final.append(c)
                continue
            buf: list[str] = []
            n = 0
            for x in c:
                buf.append(x)
                if x.strip():
                    n += 1
                if n >= max_lines:
                    final.append(buf)
                    buf, n = [], 0
            if buf:
                final.append(buf)
        for k, c in enumerate(final, 1):
            out.append((f"{name}·{k}", c) if len(final) > 1 else (name, c))
    return out


def make_anthology_rule(vol_from_name: bool = True, min_lines: int = 15):
    """生成全唐诗/全宋词式切章规则。

    vol_from_name=True 时从文件名取「卷N」。
    min_lines：正文行数低于此值的块并入前一章 —— 全唐诗卷 1 按作者切成 921
    章，其中大量 3~6 行的零散块（如「昭宗皇帝 3 行」），单独成章只会把目录
    撑爆，合并后章节数降到可导航的量级。
    """
    def _rule(lines: list[str]) -> list[tuple[str, list[str]]]:
        norm = _wrap_long_lines(_denorm(lines))
        runs = _item_runs(norm)
        if len(runs) < 3:
            return rule_whole(lines)
        authors = {r[0] for r in runs}
        vol = ""
        if vol_from_name and lines:
            m = re.search(r"卷\s*0*(\d+)", lines[0])
            if m:
                vol = f"卷{m.group(1)}"

        # 比值判据：块数 / 作者数 < 1.3 → 作者连排式
        by_author = len(runs) / max(1, len(authors)) < 1.3

        heads: dict[int, str] = {}
        if by_author:
            for auth, a, _b in runs:
                heads[a] = auth
        else:
            # 先按块统计正文行数，尾块与前块合并到 min_lines 以上
            merged: list[tuple[str, int]] = []      # (首作者, 起始行)
            buf_auth, buf_start, buf_weight = None, 0, 0
            for auth, a, b in runs:
                weight = sum(1 for s in norm[a:b] if s.strip())
                if buf_auth is None:
                    buf_auth, buf_start, buf_weight = auth, a, weight
                    continue
                if buf_weight >= min_lines:
                    merged.append((buf_auth, buf_start))
                    buf_auth, buf_start, buf_weight = auth, a, weight
                else:
                    buf_weight += weight          # 太小，并进当前章
            if buf_auth is not None:
                if buf_weight >= min_lines or not merged:
                    merged.append((buf_auth, buf_start))
                # 否则尾块并入上一章（不新增 head）
            for auth, a in merged:
                heads[a] = f"{vol}·{auth}" if vol else auth
        # 两种编排都需上界收敛：作者连排时单作者可独占近万行（卷08 白居易
        # 8896 行），顺序编号时也有长块（卷07 孟郊 2378 行）—— 一律按 600 行
        # 二次均分，保住 EPUB 内导航可用性。
        return _split_oversized(_split_at(norm, heads), max_lines=600)
    return _rule


# ── 规则 17：集 → 卷 → 作者 三层式（全上古三代秦汉三国六朝文）──
def rule_super_anthology(lines: list[str]) -> list[tuple[str, list[str]]]:
    """《全上古三代秦汉三国六朝文》严可均辑：15 集 × 卷 × 作者。

    体例（前 26 行已探明）：
        全上古三代文 / 全秦文 / … / 先唐文 / 跋     ← 总目，行 6~21
        全上古三代文                                ← 正文起始，行 22
        卷一
        太昊                                        ← 作者
        黄帝
        …

    坑 1（修正）：总目判定不能靠「后一行是否卷N」—— 全秦文后跟「◎始皇帝」、
          全三国文后跟「卷一·魏一」，都不匹配卷N。改用**行距**：总目是 6~21 行
          一气相串的集名块（相邻间距 ≤1），正文里的集名行彼此相隔数千行。
    坑 2（修正）：作者行不能只看「短汉字行 + 后有正文」—— 实测误判「刻璧东沈於雒」
          「为书谢春申君」等文中句子，切出 1204 行假章。改为只保留**≥3 行密集
          相邻（间距 ≤2）的候选簇**（作者名单块），孤立句子被排除。
    坑 3：卷名带「全隋文·卷三十六」这种，集名必须参与章名，否则 15 集间卷号重号。
    坑 4：全三国文的卷号带后缀（「卷一·魏一」），正则必须允许 `卷N·后缀`，
          否则整集塌缩成 1 章（5861 行）。
    坑 5：原文缺作者标记的长段（卷十六谶纬 2504 行）无法靠标题识别，靠
          `_split_oversized` 按 400 行二次切分兜底；该段无空行，还需硬切。
    """
    norm = _wrap_long_lines(_denorm(lines))
    set_re = re.compile(r"^全[上后先秦汉魏周齐陈隋梁宋三国两晋北]{0,8}[\u4e00-\u9fff]{0,4}文$")
    # 卷号允许后缀：全三国文作「卷一·魏一」，全隋文作「卷三十六」
    juan_re = re.compile(r"^(?:巻|卷)[一二三四五六七八九十百]+(?:\s*[·．.、]\s*\S{1,6})?$")
    juan_base = re.compile(r"^(?:巻|卷)[一二三四五六七八九十百]+")

    set_idx = [i for i, s in enumerate(norm) if set_re.match(s.strip())]
    juan_idx = [i for i, s in enumerate(norm) if juan_re.match(s.strip())]
    if len(juan_idx) < 5:
        return rule_whole(lines)

    # 坑 1（修正）：总目判定不能靠「后一行是否卷N」—— 全秦文后跟「◎始皇帝」、
    # 全三国文后跟「卷一·魏一」，都不匹配卷N。改用**行距**：总目是 6~21 行
    # 一气相串的集名块（相邻间距 ≤1），正文里的集名行彼此相隔数千行。
    toc = []
    if set_idx:
        run = [set_idx[0]]
        for i in set_idx[1:]:
            if i - run[-1] <= 1:
                run.append(i)
            else:
                if len(run) >= 5:
                    toc = run
                    break
                run = [i]
        else:
            if len(run) >= 5:
                toc = run
    body_start = (max(toc) + 1) if toc else 0
    set_idx = [i for i in set_idx if i >= body_start]
    if not set_idx:
        set_idx = [0]

    def cur_set(i: int) -> str:
        s = ""
        for j in set_idx:
            if j < i:
                s = _norm(norm[j])
            else:
                break
        return s

    # 坑 3：章名 = 集·卷（卷号在 15 集间重号，必须带集名）
    heads: dict[int, str] = {}
    for i in juan_idx:
        if i < body_start:
            continue
        st = cur_set(i)
        heads[i] = f"{st}·{_norm(norm[i])}" if st else _norm(norm[i])
    if len(heads) < 5:
        return rule_whole(lines)

    # 坑 4：无卷的集（全秦文）须补一个集级章头
    for i in set_idx:
        has_juan = False
        for j in juan_idx:
            if j >= i:
                has_juan = True
                break
        if not has_juan:
            continue
        # 该集第一处卷号之前若无集级头，补上
        prev = max((j for j in juan_idx if j < i), default=-1)
        heads.setdefault(i, _norm(norm[i]))

    heads = _subdivide_by_author(norm, set(set_idx) | set(juan_idx), heads)
    heads = _drop_micro_chapters(norm, heads, min_lines=6)
    return _split_oversized(_split_at(norm, heads))


def _drop_micro_chapters(norm: list[str], heads: dict[int, str],
                         min_lines: int = 6) -> dict[int, str]:
    """正文行数 < min_lines 的章并入前一章（作者细分过密时用）。"""
    pos = sorted(heads)
    if not pos:
        return heads
    keep: dict[int, str] = {pos[0]: heads[pos[0]]}
    for n in range(1, len(pos)):
        i = pos[n]
        end = pos[n + 1] if n + 1 < len(pos) else len(norm)
        if sum(1 for s in norm[i:end] if s.strip()) >= min_lines:
            keep[i] = heads[i]
    return keep


def _subdivide_by_author(norm: list[str], skip: set[int],
                         base: dict[int, str]) -> dict[int, str]:
    """在卷范围内按作者短行再切一层：章名「集·卷N·作者」。

    坑 2（修正）：作者行判据不能只看「短汉字行 + 后有正文」—— 实测误判出
    「刻璧东沈於雒」「为书谢春申君」等文中句子，切出 1204 行的假章。

    真作者行的强特征是**连续排列**：卷二「太昊 / 炎帝 / 黄帝 / 少昊 …」几十个
    短行连成一片（每行都是一个作者名，后面才有正文）。而文中句子是孤立的。
    故先取候选行，再只保留 **≥3 行密集相邻**（间距 ≤2）的候选簇。
    """
    cand: dict[int, str] = {}
    for i in sorted(base):
        end = next((j for j in sorted(base) if j > i), len(norm))
        for k in range(i + 1, end):
            s = norm[k].strip()
            if not s or k in skip or not re.fullmatch(r"[\u4e00-\u9fff]{2,8}", s):
                continue
            has_body = False
            for j in range(k + 1, min(k + 6, end)):
                t = norm[j].strip()
                if len(t) > 15 and re.search(r"[。！？；]", t):
                    has_body = True
                    break
            if has_body:
                cand[k] = s

    # 只保留密集相邻的候选簇（作者名单块）
    cpos = sorted(cand)
    keep: set[int] = set()
    run: list[int] = []
    for k in cpos:
        if run and k - run[-1] <= 2:
            run.append(k)
        else:
            if len(run) >= 3:
                keep.update(run)
            run = [k]
    if len(run) >= 3:
        keep.update(run)

    out: dict[int, str] = {}
    for i in sorted(base):
        out[i] = base[i]
    for k in sorted(keep):
        vol = ""
        for b in sorted(base):
            if b < k:
                vol = base[b]
            else:
                break
        out[k] = f"{vol}·{cand[k]}" if vol else cand[k]
    return out


# ── 规则 18：序号.卦名（卦N）式（周易：01. 乾（卦一））────
_RE_HEX = re.compile(r"^\d{1,2}\s*[.．、]\s*\S{1,8}\s*（卦[一二三四五六七八九十百]+）\s*$")


def rule_hexagram(lines: list[str]) -> list[tuple[str, list[str]]]:
    """周易：正文篇名形如「01. 乾（卦一）」，而「上经/下经/系辞上…」是分部大题。

    坑 1：文件头部 3~9 行是总目（上经/下经/系辞上/系辞下/说卦/序卦/杂卦），
          与正文同名 —— 用「后一行是否为卦名行」区分（目录后跟目录，正文后跟正文）。
    坑 2：分部大题（上经/下经）也要保留为章，否则 64 卦无处归属。
    """
    norm = _wrap_long_lines(_denorm(lines))
    hex_idx = [i for i, s in enumerate(norm) if _RE_HEX.match(s.strip())]
    if len(hex_idx) < 8:
        return rule_whole(lines)

    part_re = re.compile(r"^(上经|下经|系辞上|系辞下|说卦|序卦|杂卦|彖传上|彖传下"
                         r"|象传上|象传下|文言)$")
    # 正文起点：第一个卦名行；它之前若出现分部大题才算正文部
    body_start = hex_idx[0]
    heads: dict[int, str] = {}
    for i, s in enumerate(norm):
        if i >= body_start:
            break
        if part_re.match(s.strip()):
            heads[i] = _norm(s)
    for i in hex_idx:
        heads[i] = _norm(norm[i])
    if len(heads) < 8:
        return rule_whole(lines)
    return _split_at(norm, heads)


# ── 规则 19：四库本 篇目块 + 正文篇名（大戴礼记）────
_RE_PIAN_NUM = re.compile(r"^(\S{2,8})第[一二三四五六七八九十百]+$")


def rule_siku_pian(lines: list[str]) -> list[tuple[str, list[str]]]:
    """大戴礼记（钦定四库全书本）：
        钦定四库全书
        大戴礼记卷一        ← 卷
        汉　戴德　撰
        王言第三十九        ← 篇目块（篇名+第N）
        哀公问五仪第四十
        …
        王言【案…】        ← 正文篇名（不带序号）
        孔子闲居曾子侍…

    坑 1：篇目块是「篇名+第N」形式，正文篇名**不带序号** —— 若直接拿篇目块
          位置切章，会切在卷首的一排目录上，正文没被切开（实测 13 章、单章
          2278 行）。
    坑 2：正文篇名后可能紧跟校勘注（「王言【案王各本讹作主…】」），须剥掉
          【…】再比对。
    坑 3：卷名行「大戴礼记卷一」要参与章名，否则 13 卷间篇章无归属。
    坑 4（关键）：篇目块**散布全书**（行 60~2168，每卷开头一簇），不是集中在
          书首。若取 `max(toc)+1` 作正文起点，只剩最后 242 行（实测 1 章）。
          正确做法：把篇目块按**密集簇**（间距 ≤3）分组，簇内所有行都排除在
          正文篇名候选之外，但正文搜索仍覆盖全书。
    """
    norm = _wrap_long_lines(_denorm(lines))
    juan_re = re.compile(r"^大戴礼记卷[一二三四五六七八九十]+$")
    toc_pian = [i for i, s in enumerate(norm) if _RE_PIAN_NUM.match(s.strip())]
    if len(toc_pian) < 5:
        return rule_whole(lines)

    pians: list[str] = []
    for i in toc_pian:
        m = _RE_PIAN_NUM.match(norm[i].strip())
        if m and m.group(1) not in pians:
            pians.append(m.group(1))
    if len(pians) < 5:
        return rule_whole(lines)

    # 篇目簇：间距 ≤3 的连续篇目行视作同一簇
    clusters: list[list[int]] = [[toc_pian[0]]]
    for i in toc_pian[1:]:
        if i - clusters[-1][-1] <= 3:
            clusters[-1].append(i)
        else:
            clusters.append([i])
    toc_set = set(toc_pian)
    # 篇目块里多篇挤在一行（「王言　　　　　　哀公问五仪」）也算目录行：
    # 把含篇名但被分隔符拆开的行一并排除。
    # 例外：带【校勘注】的行是**正文篇名**（只有正文编号本才附校注），不能排。
    for i in range(len(norm)):
        s = norm[i].strip()
        if s in pians or "【" in s:
            continue
        for pn in pians:
            if pn in s and s != pn and len(s) < 30:
                toc_set.add(i)
                break

    jidx = [i for i, s in enumerate(norm) if juan_re.match(s.strip())]
    # 卷名行在同一卷可能重复出现（篇目前后各一次）—— 只保留每卷首次
    seen_juan: set[str] = set()
    jidx = [i for i in jidx
            if not (_norm(norm[i]) in seen_juan
                    or seen_juan.add(_norm(norm[i])))]

    heads: dict[int, str] = {}
    for i in jidx:
        heads[i] = _norm(norm[i])

    # 正文篇名必须出现在某个卷名之后；卷前的残留篇名（篇目块泄漏）丢弃
    first_juan = jidx[0] if jidx else 0

    def cur_juan(i: int) -> str:
        v = ""
        for j in jidx:
            if j < i:
                v = _norm(norm[j])
            else:
                break
        return v

    for i in range(first_juan, len(norm)):
        if i in toc_set:
            continue
        s = norm[i].strip()
        if not s or len(s) > 40:
            continue
        bare = re.sub(r"【.*?】", "", s).strip()
        if bare in pians:
            j = cur_juan(i)
            heads[i] = f"{j}·{bare}" if j else bare
    if len(heads) < 5:
        return rule_whole(lines)
    return _split_oversized(_split_at(norm, heads))


# ══════════════════════════════════════════════════════════════
#  史部规则（第 18~20 条）
#  ─────────────────────────────────────────────────────────────
#  史部的坑与经部不同：经部的问题多是「标题格式各异」，史部的问题
#  是「目录与正文用同一套标题」，且同一部书里两种体例并存
#  （史记白文本「卷一 五帝本纪第一」／三家注本「史记卷N」独占行）。
#  下面三条按体例分，不按书名分。
# ══════════════════════════════════════════════════════════════

# ── 规则 18：正史卷题（卷N + 篇名，目录与正文同形）────────
# 卷题可能带书名前缀：白文本史记／汉书的目录写「卷一 五帝本纪第一」，
# 而正文写「后汉书卷二 显宗孝明帝纪 第二」「史记卷一 五帝本纪第一」。
# 后汉书最典型：100 个目录卷题都不带前缀，100 个正文卷题里 99 个带
# 「后汉书」三字，只有首卷漏写。不收前缀就只切出 1 章。
# （_VOL_BOOK 的定义已上移到 _RE_VOL_GLUE 之前，供 _head_display 共用。）
# 行首括注前缀：白文本史记把省略的表写作「（表略）卷十五 六国年表第三」，
# 不收前缀就会漏掉「表」类十卷。
_RE_LEAD_NOTE = re.compile(r"^[（(][^）)]{1,8}[）)]\s*")
_RE_VOL_BOOK_PREFIX = re.compile(rf"^(?:{_VOL_BOOK})[\s\u3000]*")
_RE_VOL_TOC = re.compile(
    rf"^(?:{_VOL_BOOK}[\s\u3000]*)?卷[一二三四五六七八九十百]+[上下]?"
    r"(?:[\s\u3000]*\S|$)"
)


def _vol_head(s: str) -> bool:
    """判断一行是否是卷题（允许书名前缀、行首括注、异体巻）。"""
    return bool(_RE_VOL_TOC.match(_RE_LEAD_NOTE.sub("", s.strip())))


# 行内卷题（战国策专有毛病）：正文有 5 处把卷题写在了上一卷正文的行尾，
# 分别是行 82 列 112「卷二 西周」、行 384 列 129「卷十 齐三」、
# 行 624 列 18「卷十七 楚四」、行 671 列 161「卷十八 赵一」、
# 行 1001 列 394「卷二十五 魏四」。不先断行，这 5 卷整卷内容并进上一卷，
# 表现为「目录 33 卷、正文 28 卷」。
# 判据：行尾、前缀 ≥20 字且以句末标点收束 —— 正文里引用卷次多在句中或带括号。
_RE_INLINE_VOL = re.compile(
    r"^(?P<pre>.{6,}[。？！…”」』])[\s\u3000]*"
    r"(?P<head>卷[一二三四五六七八九十]{1,3}[\s\u3000]+[\u4e00-\u9fa5]{1,3})$"
)


def _break_inline_heads(norm: list[str]) -> list[str]:
    """把粘在上一行行尾的卷题拆成独立行。"""
    out: list[str] = []
    for s in norm:
        m = _RE_INLINE_VOL.match(s.strip())
        if m:
            out.append(m.group("pre"))
            out.append(m.group("head").strip())
        else:
            out.append(s)
    return out


_RE_VOL_NUM = re.compile(r"卷([一二三四五六七八九十百]+)")


def _vol_key(s: str) -> str:
    """卷题的比较键：剥行首括注、剥书名前缀、去空白。"""
    return _RE_LEAD_NOTE.sub("", _RE_VOL_BOOK_PREFIX.sub("", _norm(s)))


def _strip_toc(hits: list[int], norm: list[str], gap: int = 5) -> list[int]:
    """剥掉开篇的内嵌目录，返回正文卷题行号。

    主判据：**目录首项与正文首项同形**。找出「出现 ≥2 次」的卷题键，
    取「第二次出现位置最早」的那个作正文起点。

    为何不用「卷号为『一』的第二次出现」：汉书目录第二行就是「卷一下
    高帝纪第一下」，`卷([一二三四五六七八九十百]+)` 只截到「一」，于是
    目录第二行被误认成正文起点，目录几乎全没剥掉（剥后仍有 239 段）。

    为何放弃行距法：史记目录末行（卷一百三十，行132）到正文首卷
    （行135）只隔 3 行，行距法把正文卷一误并进目录段，导致卷一丢失。

    为何放弃字数法：「卷一上 高帝纪第一上」后接「高祖，沛丰邑中阳里
    人也，姓刘氏。」只有 18 字，被 28 字阈值拒掉，汉书只剩 19 章。

    退化路径：若没有重复键，回退行距法 —— 目录段内卷题行彼此相邻
    （间隔 ≤ gap），正文段之间隔着整卷正文（实测最小 34 行）。
    """
    if len(hits) < 10:
        return hits
    pos: dict[str, list[int]] = {}
    for i in hits:
        pos.setdefault(_vol_key(norm[i]), []).append(i)
    cands = [v[1] for v in pos.values() if len(v) >= 2]
    if cands:
        rest = [i for i in hits if i >= min(cands)]
        if len(rest) >= 5:
            return rest
    seg = [hits[0]]
    for i in hits[1:]:
        if i - seg[-1] > gap:
            break
        seg.append(i)
    rest = [i for i in hits if i > seg[-1]]
    if len(seg) < 5 or len(rest) < 5:
        return hits
    return rest


def rule_volume_toc(lines: list[str],
                    max_lines: int = 400) -> list[tuple[str, list[str]]]:
    """国语／战国策／史记／汉书／后汉书体例：开篇一份内嵌目录，
    其后才是正文，两处卷题行同形（至多差书名前缀与空格数）。

    坑 1（后汉书）：目录末尾「卷九十 乌桓鲜卑列传第八十」之后，还有一份
          「志第一 律历上」…「志第三十」的志目录共 33 行。志题不匹配
          `^卷`，会落进「卷首」章。保留 —— 志目录本身可读。
    坑 2（汉书）：目录写「卷一上 高帝纪第一上」（1 空格），正文写
          「卷一上  高帝纪第一上」（2 空格），传的部分又写
          「卷三十一陈胜项籍传第一」（无空格）。_norm 去空白后同形，
          靠卷号「一」的二次出现定位正文起点（见 _strip_toc）。
    坑 3（汉书）：目录后插了一行书名「汉　书」，正文卷题前还有空行。
    坑 4（战国策）：5 处正文卷题粘在上一卷正文行尾，须先 _break_inline_heads。
    """
    norm = _break_inline_heads(_wrap_long_lines(_denorm(lines)))
    hits = [i for i, s in enumerate(norm) if _vol_head(s)]
    if len(hits) < 5:
        return rule_whole(lines)
    body_idx = _strip_toc(hits, norm)
    heads = {i: _squeeze(norm[i]) for i in body_idx}
    if len(heads) < 5:
        return rule_whole(lines)
    return _split_oversized(_split_at(norm, heads, min_body=2, keep_head=True), max_lines)


# ── 规则 19：三国志四库本体例 ────────────────────────────
_RE_SANZHI = re.compile(r"^(魏|蜀|吴)志[卷巻][一二三四五六七八九十]+$")
_RE_SANZHI_KAO = re.compile(r"^(魏|蜀|吴)志[卷巻][一二三四五六七八九十]+考证$")


def rule_sanguozhi(lines: list[str],
                   max_lines: int = 400) -> list[tuple[str, list[str]]]:
    """三国志四库本体例（与其它正史都不同，必须单列）。

    体例：每卷正文前依次写「魏志卷一」／「晋著作郎…陈寿撰」／
    「宋太中大夫…裴松之注」；卷末**又把同样的卷题写两遍**
    （「魏志卷一」＋「魏志卷一考证」），其后才是四库馆臣的校勘记
    （大量「○宋本作…」）。

    判据：正文卷题后 1~4 行内必出现撰者行（含「撰」或「裴松之注」）。
    裸卷题（无撰者行）= 考证段的起点，章名加「·考证」后缀。
    这样正文与校勘记分离，读正文时不被「○监本脱某字」打断。

    另注：本文件异体字混用，「魏志卷」与「魏志巻」两种写法都存在，
    故正则同时收 卷/巻（_norm 只为章名归一，匹配须先于归一）。
    """
    norm = _wrap_long_lines(_denorm(lines))
    heads: dict[int, str] = {}
    seen: set[str] = set()
    for i, s in enumerate(norm):
        t = s.strip()
        m = _RE_SANZHI_KAO.match(t)
        if m:
            name = _norm(m.group(0).replace("考证", "·考证"))
            # 卷末把「魏志卷一考证」写两遍，一遍用「卷」一遍用异体「巻」；
            # 归一化后同键，两个位置会切出两章同名（章节目录里重复出现）。
            if name in seen:
                continue
            seen.add(name)
            heads[i] = name
            continue
        m = _RE_SANZHI.match(t)
        if m:
            follow = "".join(norm[j].strip()
                             for j in range(i + 1, min(i + 5, len(norm))))
            base = _norm(m.group(0))
            name = base if ("撰" in follow or "裴松之注" in follow) \
                else base + "·考证"
            if name in seen:
                continue
            seen.add(name)
            heads[i] = name
    if len(heads) < 5:
        return rule_whole(lines)
    return _split_oversized(_split_at(norm, heads, min_body=2, keep_head=True), max_lines)


# ── 规则 20：史记三家注本 ────────────────────────────────
_RE_SJ3 = re.compile(r"^史记卷[一二三四五六七八九十百]+$")


def rule_shiji_sanjiazhu(lines: list[str],
                         max_lines: int = 400) -> list[tuple[str, list[str]]]:
    """史记三家注体例：正文卷题作「史记卷N」独占一行，下一行是篇名
    （「五帝本纪第一」）。与白文本「卷一 五帝本纪第一」（同在一行）
    不同，故不能与 rule_volume_toc 共用。

    开篇约 520 行是三家注序、论史例／注例／字例／音例、谥法解、列国
    分野，以及**两份目录**（一份「卷N篇名」式、一份「史記卷N→页码」式）。
    这里「史记卷N」独占行只在正文出现，目录天然被排除，无需另设分界。
    """
    norm = _wrap_long_lines(_denorm(lines))
    hits = [i for i, s in enumerate(norm) if _RE_SJ3.match(s.strip())]
    if len(hits) < 5:
        return rule_whole(lines)
    heads: dict[int, str] = {}
    for i in hits:
        name = _norm(norm[i])
        for j in range(i + 1, min(i + 3, len(norm))):
            s = norm[j].strip()
            if s:
                if len(s) <= 20:
                    name = f"{name} {_norm(s)}"
                break
        heads[i] = name
    return _split_oversized(_split_at(norm, heads, min_body=2, keep_head=True), max_lines)


def _register_rules() -> dict[str, object]:
    """集中登记「文件相对路径 → 切章规则」。

    放在所有规则函数定义之后（原本是模块级字面量，因引用 make_anthology_rule
    而触发 NameError）。键的写法约定：
      * 02_十三经 下的书用「分类/书名.txt」（相对该根目录）
 * 其它根用「一级/二级/文件名.txt」（相对阅读文库根目录）
    """
    r: dict[str, object] = {}
    # ── 十三经：三礼 ──
    r["三礼/周礼.txt"] = rule_ordinal
    r["三礼/仪礼.txt"] = rule_ordinal
    r["三礼/礼记.txt"] = rule_toc_embedded
    r["三礼/大戴礼记.txt"] = rule_siku_pian
    # ── 十三经：五经 ──
    r["五经/周易.txt"] = rule_hexagram
    r["五经/尚书.txt"] = rule_toc_embedded
    r["五经/诗经 白文.txt"] = rule_shijing
    # ── 十三经：春秋三传 ──
    r["春秋三传/春秋左传.txt"] = rule_duke
    r["春秋三传/春秋公羊传.txt"] = rule_duke
    r["春秋三传/春秋谷梁传.txt"] = rule_duke
    # ── 十三经：孝经 / 尔雅 ──
    r["孝经/孝经.txt"] = rule_circle
    r["孝经/孝经注疏 唐玄宗注邢昺疏.txt"] = rule_circle
    r["尔雅/尔雅.txt"] = rule_ordinal
    r["尔雅/尔雅注疏 郭璞注邢昺疏.txt"] = rule_dot_volume
    r["尔雅/说文解字.txt"] = rule_shuowen
    # ── 十三经：注疏 ──
    r["注疏/周易正义 王弼注孔颖达疏.txt"] = rule_vol_head
    r["注疏/尚书正义 孔安国传孔颖达疏.txt"] = rule_volume_runs
    r["注疏/礼记正义 郑玄注孔颖达疏.txt"] = rule_volume_runs
    r["注疏/春秋左传正义 杜预注孔颖达疏.txt"] = rule_volume_runs
    r["注疏/论语注疏 何晏集解邢昺疏.txt"] = rule_bullet_head
    r["注疏/孟子注疏 赵岐注孙奭疏.txt"] = rule_bullet_head

    # ── 先秦四书（短篇，按段）──
    r["01_先秦/四书/大学.txt"] = rule_blank_para
    r["01_先秦/四书/中庸.txt"] = rule_blank_para
    # ── 汉魏六朝总集与文纪 ──
    r["03_先秦汉魏六朝/总集/六臣注文选.txt"] = rule_juan_line
    r["03_先秦汉魏六朝/断代文纪/东汉文纪.txt"] = rule_juan_sticky
    r["03_先秦汉魏六朝/断代文纪/六朝文絜.txt"] = rule_juan_poem
    # ── 唐宋诗词总集（卷 01~29 / 01~11，文件名零填充两位）──
    for n in range(1, 30):
        r[f"06_唐宋/诗/全唐诗 卷{n:02d}.txt"] = make_anthology_rule()
    for n in range(1, 12):
        r[f"06_唐宋/词/全宋词 卷{n:02d}.txt"] = make_anthology_rule()
    # ── 严可均辑全上古文（15 集 × 卷 × 作者）──
    r["03_先秦汉魏六朝/散文总集/全上古三代秦汉三国六朝文 严可均辑.txt"] = \
        rule_super_anthology
    # ── 史部：先秦 ──
    r["04_史部/先秦/国语.txt"] = rule_volume_toc
    r["04_史部/先秦/战国策.txt"] = rule_volume_toc
    # ── 史部：正史 ──
    r["04_史部/正史/史记.txt"] = rule_volume_toc
    r["04_史部/正史/史记 三家注 集解索隐正义.txt"] = rule_shiji_sanjiazhu
    r["04_史部/正史/汉书.txt"] = rule_volume_toc
    r["04_史部/正史/后汉书.txt"] = rule_volume_toc
    r["04_史部/正史/三国志.txt"] = rule_sanguozhi
    return r


RULES = _register_rules()


def _key(rel: str) -> str:
    return rel.replace("\\", "/")


def build_one(src: Path, rel: str, audit: bool = False) -> tuple[bool, str]:
    p = src / rel
    if not p.exists():
        return False, "缺文件"
    rule = RULES.get(_key(rel))
    if rule is None:
        rule = rule_toc_embedded          # 未声明者给个稳妥默认
        tag = "（未声明·默认）"
    else:
        tag = ""
    lines = load_lines(p)
    ch = rule(lines)
    if audit:
        names = [c[0][:16] for c in ch[:4]]
        return True, f"{len(ch):>5} 章   {names}"
    if len(ch) <= 1:
        return True, "1 章（不生成 EPUB）"
    title = p.stem
    ep = Epub(title, desc=f"共 {len(ch)} 章")
    for name, body in ch:
        ep.add(name, "".join(f"<p>{html.escape(x)}</p>" for x in body if x.strip()))
    out = p.with_suffix(".epub")
    ep.write(out)
    return True, f"{len(ch):>5} 章 → {out.stat().st_size:>10,}B{tag}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True,
                    help="书库根目录；多个用 ; 分隔")
    ap.add_argument("--audit", action="store_true", help="只报章数，不写文件")
    ap.add_argument("--only", help="正则筛选 rel（调试用）")
    a = ap.parse_args()

    roots = [Path(x.strip()) for x in a.src.split(";") if x.strip()]
    for r in roots:
        if not r.exists():
            print(f"源目录不存在：{r}", file=sys.stderr)
            return 2

    # RULES 的键分两类：十三经根下用「分类/书.txt」，其余根用「一级/二级/文件.txt」。
    # 逐个根试探：命中即以该根为基准。
    def resolve(rel: str) -> Path | None:
        for r in roots:
            p = r / rel
            if p.exists():
                return p
        # 十三经根：键不含一级目录时补 02_十三经
        for r in roots:
            p = r / "02_十三经" / rel
            if p.exists():
                return p
        return None

    pat = re.compile(a.only) if a.only else None
    ok = fail = 0
    for rel in sorted(RULES):
        if pat and not pat.search(rel):
            continue
        p = resolve(rel)
        if p is None:
            print(f"  ✗ {rel:<46} 缺文件")
            fail += 1
            continue
        rule = RULES[rel]
        try:
            ch = rule(load_lines(p))
        except Exception as e:
            print(f"  ✗ {rel:<46} {type(e).__name__}: {e}")
            fail += 1
            continue
        if a.audit:
            ws = [sum(1 for x in b if x.strip()) for _, b in ch]
            print(f"  ✓ {rel:<46} {len(ch):>5} 章  行 min/中/{max(ws)}"
                  f" = {min(ws)}/{sorted(ws)[len(ws)//2]}/{max(ws)}")
            for n, b in ch[:2]:
                print(f"        · {n}")
            ok += 1
            continue
        if len(ch) <= 1:
            print(f"  · {rel:<46} 1 章（跳过）")
            ok += 1
            continue
        try:
            ep = Epub(p.stem, desc=f"共 {len(ch)} 章")
            for name, body in ch:
                ep.add(name, "".join(f"<p>{html.escape(x)}</p>"
                                     for x in body if x.strip()))
            out = p.with_suffix(".epub")
            ep.write(out)
            print(f"  ✓ {rel:<46} {len(ch):>5} 章 → {out.stat().st_size:>11,}B")
            ok += 1
        except Exception as e:
            print(f"  ✗ {rel:<46} {type(e).__name__}: {e}")
            fail += 1

    print(f"\n成功 {ok} / 失败 {fail}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

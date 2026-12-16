#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""从殆知阁 daizhigev20 补拉十三经白文、重要注本与前四史等史部要籍。

只拉**阅读用**的条目：白文原经 + 少数权威注本。不拉全部注疏
（儒藏礼记一类就有几十种注疏，总量过大，且注疏属研究层而非阅读层）。

史部同理：只取前四史 + 国语战国策，各配一份关键注本（史记三家注），
不拉《晋书》以下二十余史。理由：文言创作参照以先秦两汉为主，
六朝以下史书文风已变，且体量过大（明史一种即 10 MB）。

用法
----
    python scripts/fetch_classics.py                 # 拉全部清单
    python scripts/fetch_classics.py --list          # 只列清单不下载
    python scripts/fetch_classics.py --out DIR       # 直接落文库目录
"""
from __future__ import annotations

import argparse
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = "https://raw.githubusercontent.com/garychowcmu/daizhigev20/master/"
UA = {"User-Agent": "Mozilla/5.0 (wenyan-authoring corpus fetcher)"}

# (儒藏相对路径, 文库子目录, 文库文件名)
# 优先白文原经；注本只取极少数权威且常用者。
SOURCES: list[tuple[str, str, str]] = [
    # ── 五经 · 易 ──
    ("易藏/易经/周易.txt",              "02_十三经/五经", "周易.txt"),
    ("易藏/易经/周易正义.txt",          "02_十三经/注疏", "周易正义 王弼注孔颖达疏.txt"),
    # ── 五经 · 书 ──
    ("儒藏/尚书/尚书.txt",              "02_十三经/五经", "尚书.txt"),
    ("儒藏/尚书/尚书正义.txt",          "02_十三经/注疏", "尚书正义 孔安国传孔颖达疏.txt"),
    # ── 五经 · 诗（已有诗经，此为带序白文）──
    ("儒藏/诗经/诗经.txt",              "02_十三经/五经", "诗经 白文.txt"),
    # ── 五经 · 礼 ──
    ("儒藏/礼经/周礼.txt",              "02_十三经/三礼", "周礼.txt"),
    ("儒藏/礼经/仪礼.txt",              "02_十三经/三礼", "仪礼.txt"),
    ("儒藏/礼经/礼记.txt",              "02_十三经/三礼", "礼记.txt"),
    ("儒藏/礼经/大戴礼记.txt",          "02_十三经/三礼", "大戴礼记.txt"),
    ("儒藏/礼经/礼记正义.txt",          "02_十三经/注疏", "礼记正义 郑玄注孔颖达疏.txt"),
    # ── 五经 · 春秋三传 ──
    ("儒藏/春秋/春秋左传.txt",          "02_十三经/春秋三传", "春秋左传.txt"),
    ("儒藏/春秋/春秋公羊传.txt",        "02_十三经/春秋三传", "春秋公羊传.txt"),
    ("儒藏/春秋/春秋谷梁传.txt",        "02_十三经/春秋三传", "春秋谷梁传.txt"),
    ("儒藏/春秋/春秋左传正义.txt",      "02_十三经/注疏", "春秋左传正义 杜预注孔颖达疏.txt"),
    # ── 孝经 ──
    ("儒藏/孝经/孝经.txt",              "02_十三经/孝经", "孝经.txt"),
    ("儒藏/孝经/孝经注疏.txt",          "02_十三经/孝经", "孝经注疏 唐玄宗注邢昺疏.txt"),
    # ── 小学 · 尔雅（训诂根本，与 lookup.py 互补）──
    ("儒藏/小学/尔雅.txt",              "02_十三经/尔雅", "尔雅.txt"),
    ("儒藏/小学/尔雅注疏.txt",          "02_十三经/尔雅", "尔雅注疏 郭璞注邢昺疏.txt"),
    ("儒藏/小学/说文解字.txt",          "02_十三经/尔雅", "说文解字.txt"),
    # ── 论语孟子（凡例：用 chinese-poetry 版，此处取注疏本互补）──
    ("儒藏/四书/论语注疏.txt",          "02_十三经/注疏", "论语注疏 何晏集解邢昺疏.txt"),
    ("儒藏/四书/孟子注疏.txt",          "02_十三经/注疏", "孟子注疏 赵岐注孙奭疏.txt"),

    # ══════════════ 史部 ══════════════
    # 选书范围：先秦两汉魏晋（文风与文言创作的参照系），不取六朝以下。
    # 目录实测依据（勿凭记忆改路径）：
    #   史藏/正史/        —— 史记 汉书/前汉书 后汉书 三国志（另有「四库」本与辑注本）
    #   史藏/别史/        —— 国语（此库无「杂史」一级）
    #   史藏/志存记录/    —— 战国策（不在别史，在志存记录，共 3 种版本）
    # ── 先秦 ──
    ("史藏/别史/国语.txt",              "04_史部/先秦", "国语.txt"),
    ("史藏/志存记录/战国策.txt",        "04_史部/先秦", "战国策.txt"),
    # ── 正史 ──
    ("史藏/正史/史记.txt",              "04_史部/正史", "史记.txt"),
    ("史藏/正史/史记集解三家注索隐正义.txt",
                                        "04_史部/正史", "史记 三家注 集解索隐正义.txt"),
    ("史藏/正史/汉书.txt",              "04_史部/正史", "汉书.txt"),
    ("史藏/正史/后汉书.txt",            "04_史部/正史", "后汉书.txt"),
    ("史藏/正史/三国志.txt",            "04_史部/正史", "三国志.txt"),
]


_RESIDUE = [
    # 分页接缝：殆知阁部分 txt 是从网页按页抓取拼接的，每页之间留下
    # 「上一页　回目录　下一页」三联，且**与下一页首句同处一行**
    # （国语 19 处，春秋左传 1 处）。不剔就跟正文粘成一句假文。
    (re.compile(r"上一页[\s\u3000]*回目录[\s\u3000]*下一页[\s\u3000]*"), ""),
    (re.compile(r"回目录[\s\u3000]*"), ""),
    # 页头导航：国语行 207 整行是导航条，行尾才是「卷五 鲁语下」——
    # 不剔的话卷五卷题既非行首也非行尾，切章时整卷并入上一卷。
    (re.compile(r"新闻[\s\u3000]+网页[\s\u3000]+贴吧[\s\u3000]+知道"
                r"[\s\u3000]+MP3[\s\u3000]+图片[\s\u3000]+国学[\s\u3000]+帮助"), ""),
    (re.compile(r"全文[\s\u3000]+书名[\s\u3000]+作者[\s\u3000]*"), ""),
]


def clean_residue(data: bytes) -> bytes:
    """剔除网页抓取残渣。只删导航串，不碰一个字正文。"""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    for pat, rep in _RESIDUE:
        text = pat.sub(rep, text)
    return text.encode("utf-8")


def fetch(rel: str, dst: Path, force: bool = False) -> int:
    if dst.exists() and not force:
        return dst.stat().st_size
    url = RAW + urllib.parse.quote(rel)
    req = urllib.request.Request(url, headers=UA)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = clean_residue(r.read())
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(data)
            return len(data)
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(2 * (attempt + 1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None, help="文库根目录；省略则落到 assets/classics/")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    if a.list:
        for rel, sub, name in SOURCES:
            print(f"  {sub}/{name}   ← {rel}")
        return 0

    out = Path(a.out) if a.out else (ROOT / "assets" / "classics")
    ok = fail = 0
    tot = 0
    for rel, sub, name in SOURCES:
        dst = out / sub / name
        try:
            n = fetch(rel, dst, force=a.force)
            tot += n
            ok += 1
            print(f"  ✓ {name:<44} {n:>10,}B")
        except Exception as e:
            fail += 1
            print(f"  ✗ {name:<44} {type(e).__name__}: {e}", file=sys.stderr)
    print(f"\n成功 {ok} / 失败 {fail}，合计 {tot:,} 字节（{tot / 1048576:.1f} MB）")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

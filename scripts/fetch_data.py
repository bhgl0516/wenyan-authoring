#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wenyan-authoring :: fetch_data.py

按需从各上游仓库/站点更新、补回韵书、词谱、训诂与诗词语料，落到 skill 的 assets/。
当前公开快照已随库附带整理时取得的全部数据（可选 shuowen 除外）；本脚本不是首次运行的前置步骤。
许可状态：chinese_word_rhyme / chinese-xinhua / chinese-poetry 为 MIT；guhanyu 与
garychowcmu/daizhigev20 上游未声明开放许可，仅按来源原样保存，不因本脚本而获得再许可。
详见仓库根目录 THIRD_PARTY_NOTICES.md。

用法:
    python fetch_data.py --all
    python fetch_data.py --rhyme        # 平水韵 / 词林正韵 / 平仄 / 词谱
    python fetch_data.py --shuowen      # 说文解字（shuowen.org，逐字 JSON）
    python fetch_data.py --xinhua       # 中华新华字典（成语/词语/汉字）
    python fetch_data.py --guhanyu      # 古汉语常用字字典（单文件 JSON）
    python fetch_data.py --poetry       # chinese-poetry 选本 + 元曲

设计要点:
  * 全部走 HTTPS 原始文件，不依赖 git clone，避免 291MB 全量数据集。
  * 大文件默认跳过，用 --include-big 显式打开。
  * 幂等：文件已存在且大小 >0 则跳过，--force 覆盖。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
GUHANYU_DIR = ASSETS / "guhanyu"
SHUOWEN_DIR = ASSETS / "shuowen"
POETRY_DIR = ASSETS / "poetry"
CLASSICAL_DIR = ASSETS / "classical"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) wenyan-authoring/1.0"
TIMEOUT = 60

# ---------------------------------------------------------------- 上游清单

_CWR = "https://raw.githubusercontent.com/charlesix59/chinese_word_rhyme/master/data/"

RHYME_SOURCES = {
    # charlesix59/chinese_word_rhyme —— 平水韵 / 词林正韵 / 平仄 / 词谱，JSON 直给
    # 注意：文件在 master 分支的 data/ 子目录下（实测 HEAD 树确认）。
    "Pingshui_Rhyme.json": _CWR + "Pingshui_Rhyme.json",        # 平水韵 106 韵
    "Cilin_Rhyme.json": _CWR + "Cilin_Rhyme.json",              # 词林正韵
    "Xinyun_Rhyme.json": _CWR + "Xinyun_Rhyme.json",            # 中华新韵（十四韵）
    "Word_Tune.json": _CWR + "Word_Tune.json",                  # 逐字平仄 {字:"平"}
    "Ci_Word_Tune.json": _CWR + "Ci_Word_Tune.json",            # 词林正韵下的平仄+韵部
    "Word_Explain.json": _CWR + "Word_Explain.json",            # 逐字古汉语释义（2.4MB）
    "Ci_Catalog.json": _CWR + "Ci_Catalog.json",                # 词谱索引
    "Ci_Tunes.json": _CWR + "Ci_Tunes.json",                    # 钦定词谱全文（19.6MB，用 --include-big）
}

# 单文件体积门槛（字节）：超过则需 --include-big
BIG_FILE_THRESHOLD = 10 * 1024 * 1024

GUHANYU_SOURCES = {
    # ksanaforge/guhanyu —— 《古汉语常用字字典》3933 字，格式 [[字, 义项1, 义项2, ...], ...]
    # 上游仓库未声明开放许可：不是 MIT；公开快照按来源附带，不作为本项目再许可的数据。
    "guhanyu.json": "https://raw.githubusercontent.com/ksanaforge/guhanyu/master/guhanyu.json",
    "guhanyu.lst": "https://raw.githubusercontent.com/ksanaforge/guhanyu/master/guhanyu.lst",
}

XINHUA_SOURCES = {
    # pwxcoo/chinese-xinhua —— 新华字典数据集（MIT License；本地参考用）
    "word.json": "https://raw.githubusercontent.com/pwxcoo/chinese-xinhua/master/data/word.json",      # 16142 汉字
    "ci.json": "https://raw.githubusercontent.com/pwxcoo/chinese-xinhua/master/data/ci.json",          # 264434 词语 (~26MB)
    "idiom.json": "https://raw.githubusercontent.com/pwxcoo/chinese-xinhua/master/data/idiom.json",    # 30895 成语 (~10MB)
    "xiehouyu.json": "https://raw.githubusercontent.com/pwxcoo/chinese-xinhua/master/data/xiehouyu.json",
}

# 典故库：成语每条带 derivation（典源出处），是做「化用」的基础。
# 落在 assets/allusion/ 下，与 xinhua 分开，因为用途不同：
# xinhua 是查「这个词什么意思」，allusion 是查「这个典出自哪、能与什么同构」。
ALLUSION_SOURCES = {
    "idiom.json": "https://raw.githubusercontent.com/pwxcoo/chinese-xinhua/master/data/idiom.json",
}

_CP = "https://raw.githubusercontent.com/chinese-poetry/chinese-poetry/master/"
# 殆知阁总集：上游仓库未声明开放许可；仅按来源原样保存，派生数据同样不纳入本项目 MIT。
_DZG = "https://raw.githubusercontent.com/garychowcmu/daizhigev20/master/"

# ---------------------------------------------------- 先秦 / 汉魏语料（断代基准）
#
# 断代的根据是「某个字/词最早在哪一代出现、哪一代起消失」。要支撑这个判断，
# 语料必须**按代分层**，而不是一锅烩——否则「汉魏风味」和「明清风味」的差别
# 会被平均掉。因此这里按断代价值分四层收：
#
#   先秦层   诗经 / 楚辞 / 论语 / 孟子 / 大学 / 中庸
#   汉魏层   曹操诗集 / 东汉文纪
#   通代层   全上古三代秦汉三国六朝文（严可均，按十五集切代，断代主轴）
#   文选层   六臣注文选（先秦→齐梁，汉魏为主）
#
# 注意：蒙学类（千字文、声律启蒙、增广贤文）**不收**。它们是明清编的启蒙读物，
# 用词浅近但混入大量明清语料，拿来当先秦基准会把断代结论带偏。
CLASSICAL_SOURCES = {
    # —— 先秦韵文 ——
    "诗经.json":   _CP + "%E8%AF%97%E7%BB%8F/shijing.json",       # 《诗经》305 篇
    "楚辞.json":   _CP + "%E6%A5%9A%E8%BE%9E/chuci.json",         # 《楚辞》（屈原等）
    # —— 先秦散文（四书） ——
    "论语.json":   _CP + "%E8%AE%BA%E8%AF%AD/lunyu.json",         # 《论语》
    "孟子.json":   _CP + "%E5%9B%9B%E4%B9%A6%E4%BA%94%E7%BB%8F/mengzi.json",
    "大学.json":   _CP + "%E5%9B%9B%E4%B9%A6%E4%BA%94%E7%BB%8F/daxue.json",
    "中庸.json":   _CP + "%E5%9B%9B%E4%B9%A6%E4%BA%94%E7%BB%8F/zhongyong.json",
    # —— 汉魏诗 ——
    "曹操诗集.json": _CP + "%E6%9B%B9%E6%93%8D%E8%AF%97%E9%9B%86/caocao.json",
}

# 大部头总集：单文件，需按代切分后才能用（见 build_classical_divisions）
CLASSICAL_BIG = {
    # 严可均《全上古三代秦汉三国六朝文》746 卷，唐前散文总集。
    # 这是断代的主轴：编者按朝代分十五集，可以精确切出每一段。
    "全上古三代秦汉三国六朝文.txt":
        _DZG + "%E9%9B%86%E8%97%8F/%E6%96%87%E6%80%BB%E9%9B%86/"
               "%E5%85%A8%E4%B8%8A%E5%8F%A4%E4%B8%89%E4%BB%A3%E7%A7%A6%E6%B1%89"
               "%E4%B8%89%E5%9B%BD%E5%85%AD%E6%9C%9D%E6%96%87.txt",
    "六臣注文选.txt":
        _DZG + "%E9%9B%86%E8%97%8F/%E6%96%87%E6%80%BB%E9%9B%86/"
               "%E5%85%AD%E8%87%A3%E6%B3%A8%E6%96%87%E9%80%89.txt",
    "东汉文纪.txt":
        _DZG + "%E9%9B%86%E8%97%8F/%E6%96%87%E6%80%BB%E9%9B%86/"
               "%E4%B8%9C%E6%B1%89%E6%96%87%E7%BA%AA.txt",
    "六朝文絜.txt":
        _DZG + "%E9%9B%86%E8%97%8F/%E6%96%87%E6%80%BB%E9%9B%86/"
               "%E5%85%AD%E6%9C%9D%E6%96%87%E7%B5%9C.txt",
}

# 严可均十五集名 —— 切代的分界标记，顺序即年代顺序
CLASSICAL_DIVISIONS = [
    "全上古三代文", "全秦文", "全汉文", "全后汉文", "全三国文", "全晋文",
    "全宋文", "全齐文", "全粱文", "全陈文", "全后魏文", "全北齐文",
    "全后周文", "全隋文", "先唐文",
]

# 集名 → 断代标签（用于统计与展示）
DIVISION_ERA = {
    "全上古三代文": "上古三代", "全秦文": "秦", "全汉文": "西汉",
    "全后汉文": "东汉", "全三国文": "三国", "全晋文": "两晋",
    "全宋文": "刘宋", "全齐文": "南齐", "全粱文": "梁", "全陈文": "陈",
    "全后魏文": "北魏", "全北齐文": "北齐", "全后周文": "北周",
    "全隋文": "隋", "先唐文": "先唐",
}

# 夹注剥离规则。
#
# 严可均的辑校注用全角括号夹在正文里，例如：
#   「丈夫丁壮不耕，天下有受其饥者。（《文子。上义》、《淮南子。齐俗训》…）」
# 不剥离的话，「上皆有而字」这类校语会被当成先秦词汇统计。
#
# 但**不能见到括号就删**：先秦原文偶有括号用于列举，一刀切会伤正文。
# 所以按长度设阈——注文通常较长，短括号（≤6 字）保留。
_NOTE_PATTERNS = [
    (re.compile(r"（[^（）]{7,600}?）"), ""),   # 长全角括号 → 夹注
    (re.compile(r"\([^()]{7,600}?\)"), ""),      # 长半角括号 → 夹注
]

POETRY_SOURCES = {
    # 选本：仿写检测最该比对的层（名篇密度最高），体量小，默认拉。
    "唐诗三百首.json": _CP + "%E5%85%A8%E5%94%90%E8%AF%97/%E5%94%90%E8%AF%97%E4%B8%89%E7%99%BE%E9%A6%96.json",
    "宋词三百首.json": _CP + "%E5%AE%8B%E8%AF%8D/%E5%AE%8B%E8%AF%8D%E4%B8%89%E7%99%BE%E9%A6%96.json",
    "楚辞.json": _CP + "%E6%A5%9A%E8%BE%9E/chuci.json",
    "元曲.json": _CP + "%E5%85%83%E6%9B%B2/yuanqu.json",
}

# 全量语料：仿写检测的覆盖面来源。分片存目录，用 --poetry-full 打开。
TANG_INDEX = _CP + "%E5%85%A8%E5%94%90%E8%AF%97/"
SONGCI_INDEX = _CP + "%E5%AE%8B%E8%AF%8D/"

SHUOWEN_API = "https://www.shuowen.org/api/{cid}"   # 网站 json 接口（若不可用则回退 GitHub raw）
SHUOWEN_RAW = "https://raw.githubusercontent.com/shuowenjiezi/shuowen/master/data/{cid}.json"


# ---------------------------------------------------------------- 基础工具

def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.read()


def download(url: str, dest: Path, force: bool = False, quiet: bool = False) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0 and not force:
        if not quiet:
            print(f"  [skip] {dest.name}  ({dest.stat().st_size/1024:.0f} KB)")
        return True
    try:
        data = _get(url)
    except Exception as exc:  # noqa: BLE001
        print(f"  [FAIL] {dest.name}: {exc}")
        return False
    if not data:
        print(f"  [FAIL] {dest.name}: empty body")
        return False
    dest.write_bytes(data)
    print(f"  [ok]   {dest.name}  ({len(data)/1024:.0f} KB)")
    return True


def validate_json(path: Path) -> bool:
    try:
        with path.open("r", encoding="utf-8") as fh:
            json.load(fh)
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  [WARN] {path.name} 不是合法 JSON: {exc}")
        return False


# ---------------------------------------------------------------- 各数据源

def fetch_rhyme(force: bool, include_big: bool = False) -> None:
    print("[韵书/词谱] charlesix59/chinese_word_rhyme")
    skipped = []
    for name, url in RHYME_SOURCES.items():
        if name == "Ci_Tunes.json" and not include_big:
            skipped.append(name)
            continue
        download(url, ASSETS / "rhyme" / name, force=force)
    for name in RHYME_SOURCES:
        p = ASSETS / "rhyme" / name
        if p.exists():
            validate_json(p)
    if skipped:
        print(f"  [skip-big] {'、'.join(skipped)}  — 需要时加 --include-big")


def fetch_guhanyu(force: bool) -> None:
    print("[训诂·古汉语] ksanaforge/guhanyu —— 《古汉语常用字字典》")
    for name, url in GUHANYU_SOURCES.items():
        download(url, GUHANYU_DIR / name, force=force)
    p = GUHANYU_DIR / "guhanyu.json"
    if p.exists():
        try:
            recs = json.loads(p.read_text(encoding="utf-8"))
            print(f"  [ok]   {len(recs)} 个词头可用（示例: {recs[0][0]}）")
        except Exception as exc:  # noqa: BLE001
            print(f"  [WARN] 解析失败: {exc}")


def fetch_xinhua(force: bool) -> None:
    print("[训诂·现代字典] pwxcoo/chinese-xinhua")
    for name, url in XINHUA_SOURCES.items():
        download(url, ASSETS / "xinhua" / name, force=force)


def fetch_poetry(force: bool) -> None:
    print("[语料·选本] chinese-poetry 唐诗三百首 / 宋词三百首 / 楚辞 / 元曲")
    for name, url in POETRY_SOURCES.items():
        download(url, POETRY_DIR / name, force=force)


def _github_ls(path: str) -> list[dict]:
    """列 GitHub 仓库目录。用于发现分片文件名（不硬编码，随上游更新）。"""
    import urllib.parse
    url = ("https://api.github.com/repos/chinese-poetry/chinese-poetry/contents/"
           + urllib.parse.quote(path))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_shards(index_url: str, prefix: str, dest_dir: Path,
                  force: bool, label: str) -> None:
    """拉取某目录下所有 prefix*.json 分片（幂等，已有则 skip）。"""
    import urllib.parse
    name = index_url.rstrip("/").split("/")[-1]
    name = urllib.parse.unquote(name)
    try:
        items = _github_ls(name)
    except Exception as exc:  # noqa: BLE001
        print(f"  [FAIL] 列目录失败 {label}: {exc}")
        return
    files = [it["name"] for it in items
             if it.get("type") == "file"
             and it["name"].startswith(prefix)
             and it["name"].endswith(".json")]
    dest_dir.mkdir(parents=True, exist_ok=True)
    ok = skip = fail = 0
    for fn in sorted(files):
        dest = dest_dir / fn
        if dest.exists() and dest.stat().st_size > 1000 and not force:
            skip += 1
            continue
        try:
            dest.write_bytes(_get(index_url + urllib.parse.quote(fn)))
            ok += 1
        except Exception:  # noqa: BLE001
            fail += 1
    print(f"  [ok]   {label}: 新增 {ok} / 已有 {skip} / 失败 {fail}"
          f"  -> {dest_dir.relative_to(ROOT)}")


def fetch_poetry_full(force: bool) -> None:
    """全量唐诗 + 宋词。仿写检测的覆盖面来源，约 57k 诗 + 21k 词（~40 MB）。"""
    print("[语料·全量] chinese-poetry 全唐诗 + 宋词")
    _fetch_shards(TANG_INDEX, "poet.tang.", POETRY_DIR / "tang", force, "唐诗")
    _fetch_shards(SONGCI_INDEX, "ci.song.", POETRY_DIR / "songci", force, "宋词")


def fetch_allusion(force: bool) -> None:
    print("[典故] pwxcoo/chinese-xinhua 成语（含典源出处）")
    for name, url in ALLUSION_SOURCES.items():
        download(url, ASSETS / "allusion" / name, force=force)
    p = ASSETS / "allusion" / "idiom.json"
    if p.exists():
        try:
            recs = json.loads(p.read_text(encoding="utf-8"))
            with_deriv = sum(1 for r in recs if r.get("derivation"))
            print(f"  [ok]   {len(recs)} 条成语，其中 {with_deriv} 条带典源")
        except Exception as exc:  # noqa: BLE001
            print(f"  [WARN] 解析失败: {exc}")


def fetch_classical(force: bool) -> None:
    """先秦 / 汉魏语料：诗经、楚辞、四书、曹操诗。断代基准的选本层。"""
    print("[语料·先秦汉魏] chinese-poetry 诗经 / 楚辞 / 四书 / 曹操诗集")
    for name, url in CLASSICAL_SOURCES.items():
        download(url, CLASSICAL_DIR / name, force=force)


def fetch_classical_big(force: bool) -> None:
    """大部头总集原文（~21MB）。落 raw/，供 build_classical_divisions 切代。"""
    print("[语料·总集] 殆知阁 全上古三代秦汉三国六朝文 / 六臣注文选 / 东汉文纪 / 六朝文絜")
    raw = CLASSICAL_DIR / "raw"
    for name, url in CLASSICAL_BIG.items():
        download(url, raw / name, force=force)


def _strip_notes(s: str) -> str:
    """剥离辑校夹注（长括号），保留短括号（可能是正文列举）。"""
    for pat, rep in _NOTE_PATTERNS:
        s = pat.sub(rep, s)
    return s


def build_classical_divisions(force: bool = False) -> None:
    """把《全上古三代秦汉三国六朝文》按严可均十五集切代，落 assets/classical/division/。

    这是断代能力的根基：切开之后，才能回答「某字最早出现在哪一代」。
    输出:
        division/<朝代>.json    —— 该代的正文段落列表
        division_index.json     —— 各代字数/段数/常用字，供快速查询
    """
    src = CLASSICAL_DIR / "raw" / "全上古三代秦汉三国六朝文.txt"
    if not src.exists():
        print("  [SKIP] 缺 全上古三代秦汉三国六朝文.txt，先跑 --classical-big")
        return

    out_dir = CLASSICAL_DIR / "division"
    out_dir.mkdir(parents=True, exist_ok=True)

    lines = src.read_text(encoding="utf-8", errors="replace").split("\n")
    marks = [(i, ln.strip()) for i, ln in enumerate(lines)
             if ln.strip() in CLASSICAL_DIVISIONS]
    # 目录区的集名集中在前 30 行内；正文里集名独占一行、彼此相隔数千行。
    toc = [i for i, _ in marks if i < 40]
    toc_end = max(toc) if toc else -1
    body_marks = [(i, d) for i, d in marks if i > toc_end]
    # 「全上古三代文」在目录里是第 1 行、正文起点紧随其后，需单独补回
    first_div = CLASSICAL_DIVISIONS[0]
    if toc_end >= 0 and (not body_marks or body_marks[0][1] != first_div):
        body_marks.insert(0, (toc_end, first_div))

    if not body_marks:
        print("  [FAIL] 未找到任何集名分界，文件格式可能已变")
        return

    index: dict[str, dict] = {}
    total = 0
    for k, (i, div) in enumerate(body_marks):
        j = body_marks[k + 1][0] if k + 1 < len(body_marks) else len(lines)
        seg = lines[i + 1:j]
        paras = []
        for ln in seg:
            s = _strip_notes(ln).strip().strip("\u3000")
            if len(s) > 60:            # 短行是卷号/作者名，非正文
                paras.append(s)
        era = DIVISION_ERA.get(div, div)
        dest = out_dir / f"{div}.json"
        if dest.exists() and not force:
            continue
        dest.write_text(json.dumps(paras, ensure_ascii=False), encoding="utf-8")
        chars = sum(len(p) for p in paras)
        index[div] = {"era": era, "paras": len(paras), "chars": chars}
        total += chars

    (CLASSICAL_DIR / "division_index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"  [ok]   切出 {len(index)} 代，共 {total:,} 字")
    for div, meta in index.items():
        print(f"         {meta['era']:<6} {meta['paras']:>6} 段  {meta['chars']:>9,} 字")


def fetch_shuowen(force: bool, limit: int = 0) -> None:
    """说文解字逐字 JSON。cid 为流水号（1 起步），本项目只需按需取用。"""
    print("[训诂·字源] 说文解字 shuowen.org")
    SHUOWEN_DIR.mkdir(parents=True, exist_ok=True)
    n_ok = 0
    cid = 1
    consecutive_fail = 0
    while limit == 0 or n_ok < limit:
        dest = SHUOWEN_DIR / f"{cid}.json"
        if dest.exists() and not force:
            n_ok += 1
            cid += 1
            continue
        ok = download(SHUOWEN_RAW.format(cid=cid), dest, force=force, quiet=True)
        if ok:
            n_ok += 1
            consecutive_fail = 0
        else:
            consecutive_fail += 1
            dest.unlink(missing_ok=True)
            if consecutive_fail >= 40:
                print(f"  连续 40 次失败，停止（约 {n_ok} 条）")
                break
        cid += 1
        if cid > 9833:  # 说文正文 9353 字 + 重文
            break
    print(f"  [ok]   说文解字 {n_ok} 条 -> {SHUOWEN_DIR}")


# ---------------------------------------------------------------- 入口

def main() -> int:
    ap = argparse.ArgumentParser(description="拉取文言文创作辅助数据")
    ap.add_argument("--all", action="store_true", help="韵书 + 古汉语 + 新华 + 典故 + 语料选本")
    ap.add_argument("--rhyme", action="store_true")
    ap.add_argument("--guhanyu", action="store_true")
    ap.add_argument("--xinhua", action="store_true")
    ap.add_argument("--allusion", action="store_true", help="成语典故库（含典源）")
    ap.add_argument("--poetry", action="store_true", help="语料选本（唐诗三百首/宋词三百首/楚辞/元曲）")
    ap.add_argument("--poetry-full", action="store_true",
                    help="全量唐诗+宋词（~40MB），仿写检测的覆盖面来源")
    ap.add_argument("--classical", action="store_true",
                    help="先秦/汉魏语料（诗经/楚辞/四书/曹操诗集），断代基准")
    ap.add_argument("--classical-big", action="store_true",
                    help="总集原文（全上古三代秦汉三国六朝文等，~21MB）")
    ap.add_argument("--classical-divisions", action="store_true",
                    help="把总集按代切分（需先跑 --classical-big）")
    ap.add_argument("--shuowen", action="store_true")
    ap.add_argument("--shuowen-limit", type=int, default=0, help="说文只取前 N 条，0=全量")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--include-big", action="store_true", help="允许下载 >10MB 的单文件")
    args = ap.parse_args()

    if not any([args.all, args.rhyme, args.guhanyu, args.xinhua, args.allusion,
                args.poetry, args.poetry_full, args.shuowen, args.classical,
                args.classical_big, args.classical_divisions]):
        ap.print_help()
        return 1

    # 大文件守卫
    if not args.include_big:
        os.environ["WENYAN_NO_BIG"] = "1"

    if args.all or args.rhyme:
        fetch_rhyme(args.force, args.include_big)
    if args.all or args.guhanyu:
        fetch_guhanyu(args.force)
    if args.all or args.xinhua:
        fetch_xinhua(args.force)
    if args.all or args.allusion:
        fetch_allusion(args.force)
    if args.all or args.poetry:
        fetch_poetry(args.force)
    if args.poetry_full:
        fetch_poetry_full(args.force)
    if args.all or args.classical:
        fetch_classical(args.force)
    if args.classical_big:
        fetch_classical_big(args.force)
    if args.classical_divisions:
        build_classical_divisions(args.force)
    if args.shuowen:
        fetch_shuowen(args.force, args.shuowen_limit)

    print("\n完成。数据目录:", ASSETS)
    return 0


if __name__ == "__main__":
    sys.exit(main())

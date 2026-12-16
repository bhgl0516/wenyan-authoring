#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""wenyan-authoring :: lookup.py

训诂 / 词义参考统一查询入口。

优先级（按用户要求）：
    1. ksanaforge/guhanyu —— 《古汉语常用字字典》（本地 assets/guhanyu/guhanyu.json）
    2. 汉典 zdic.net —— 在线页（康熙字典 + 说文解字注 + 基本解释 + 音韵方言 + 字源字形）
    3. 本地补充 —— shuowen.org 说文、chinese-xinhua 新华、chinese_word_rhyme 释义

用法:
    python lookup.py 阿
    python lookup.py 阿 --sources guhanyu,zdic
    python lookup.py 阿 --json          # 机器可读
    python lookup.py 阿 --no-network    # 只用本地离线数据

输出遵循「训诂四栏」：本义/古义、书证、引申脉络、朝代断代提示。
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
GUHANYU_JSON = ASSETS / "guhanyu" / "guhanyu.json"
SHUOWEN_DIR = ASSETS / "shuowen"
XINHUA_DIR = ASSETS / "xinhua"
RHYME_DIR = ASSETS / "rhyme"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"
ZDIC_URL = "https://www.zdic.net/hans/{char}"
TIMEOUT = 25
MAX_BYTES = 4_000_000


# ------------------------------------------------------------------ 工具

def _strip_tags(fragment: str) -> str:
    """把汉典 HTML 片段转成纯文本；<img alt> 里的缺字一并还原为可见字。"""
    fragment = re.sub(r"<script\b.*?</script>", "", fragment, flags=re.S | re.I)
    fragment = re.sub(r"<style\b.*?</style>", "", fragment, flags=re.S | re.I)
    # 汉典部分生僻字以图片呈现：能取到 alt 就还原为文字，取不到则留空
    def _alt(m: re.Match) -> str:
        tag = m.group(0)
        a = re.search(r"""\balt\s*=\s*["']([^"']*)["']""", tag, flags=re.I)
        return html.unescape(a.group(1)) if a else ""

    fragment = re.sub(r"<img\b[^>]*>", _alt, fragment, flags=re.I)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    fragment = html.unescape(fragment)
    fragment = fragment.replace("\u00a0", " ")
    return re.sub(r"[ \t\u3000]+", " ", fragment).strip()


def _get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        raw = resp.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"响应超过 {MAX_BYTES} 字节上限")
    for enc in ("utf-8", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


# ------------------------------------------------------------------ 1. guhanyu

_guhanyu_cache: dict[str, list[str]] | None = None


def load_guhanyu() -> dict[str, list[str]]:
    global _guhanyu_cache
    if _guhanyu_cache is not None:
        return _guhanyu_cache
    if not GUHANYU_JSON.exists():
        _guhanyu_cache = {}
        return _guhanyu_cache
    recs = json.loads(GUHANYU_JSON.read_text(encoding="utf-8"))
    _guhanyu_cache = {r[0]: r[1:] for r in recs if r}
    return _guhanyu_cache


def lookup_guhanyu(char: str) -> dict | None:
    db = load_guhanyu()
    if not db:
        return {"error": "本地未安装 guhanyu 数据，先运行: python fetch_data.py --guhanyu"}
    if char not in db:
        return None
    senses = db[char]
    # 义项形如 ["㈠ā詞頭…", "①〈名〉山陵；大丘。王勃《…》：「…」", ...]
    parsed, cur_head = [], None
    for s in senses:
        s = s.strip()
        m_reading = re.match(r"^[㈠㈡㈢㈣㈤㈥㈦㈧㈨㈩]\s*(.*)$", s)
        if m_reading:
            cur_head = m_reading.group(1)
            continue
        m_sense = re.match(r"^([①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮])\s*(.*)$", s)
        body = m_sense.group(2) if m_sense else s
        # 拆〈词性〉与书证
        pos = ""
        m_pos = re.search(r"〈([^〉]+)〉", body)
        if m_pos:
            pos = m_pos.group(1)
            body = body.replace(f"〈{pos}〉", "", 1)   # 词性单列，正文里去掉重复
        books = re.findall(r"《([^》]+)》", body)
        parsed.append({
            "reading": cur_head or "",
            "pos": pos,
            "text": body,
            "books": books,
        })
    if not parsed:
        return {"source": "古汉语常用字字典 (ksanaforge/guhanyu)", "char": char,
                "error": "本地条目存在，但未解析出义项（数据格式可能改变）"}
    return {"source": "古汉语常用字字典 (ksanaforge/guhanyu)", "char": char, "senses": parsed}


# ------------------------------------------------------------------ 2. 汉典 zdic

def lookup_zdic(char: str) -> dict:
    q = urllib.parse.quote(char)
    try:
        page = _get(ZDIC_URL.format(char=q))
    except Exception as exc:  # noqa: BLE001
        return {"source": "汉典 zdic.net", "char": char, "error": str(exc)}

    out: dict = {"source": "汉典 zdic.net", "char": char, "url": ZDIC_URL.format(char=q)}

    # --- 字形结构 / 部首 / 笔画（meta-row 区）
    meta = {}
    for m in re.finditer(r'class="meta-row"[^>]*>(.*?)</div>', page, flags=re.S):
        txt = _strip_tags(m.group(1))
        if "：" in txt:
            k, _, v = txt.partition("：")
            meta[k.strip()] = v.strip()
    if meta:
        out["字形"] = meta

    # --- 康熙字典（dict-ancient 块，含【唐韻】反切、引证）
    m = re.search(r'(?s)<div class="dict-ancient".*?(?=<div class="(?:dict-section|sidebar|footer)|</main>)', page)
    if m:
        kx = _strip_tags(m.group(0))
        if kx:
            out["康熙字典"] = kx

    # --- 说文解字注（swbf=本文，swdz=段注）
    m = re.search(r"(?s)<h3[^>]*>说文解字注</h3>(.*?)(?=</div>)", page)
    if m:
        seg = m.group(1)
        benwen = "".join(_strip_tags(x) for x in re.findall(r'<span class="swbf">(.*?)</span>', seg, flags=re.S))
        duanzhu = "".join(_strip_tags(x) for x in re.findall(r'<span class="swdz">(.*?)</span>', seg, flags=re.S))
        ywyy = "".join(_strip_tags(x) for x in re.findall(r'<span class="ywyy">(.*?)</span>', seg, flags=re.S))
        out["说文解字注"] = {"说文原文": (benwen + ywyy).strip(), "段玉裁注": duanzhu.strip()}

    # --- 基本解释（dict-section 内 xxjs / 详细解释）
    for cls, label in (("xxjs-section", "详细解释"), ("guoyu-section", "國語辭典")):
        m = re.search(r'(?s)<div class="%s".*?(?=<div class="dict-section|</main>)' % cls, page)
        if m:
            txt = _strip_tags(m.group(1))
            if txt:
                out[label] = txt[:4000]

    # --- 字源字形演化（金文/小篆/隶书 图链接）
    evo = []
    for m in re.finditer(r'(?s)<figure class="glyph-grid__item">.*?<img src="([^"]+)"[^>]*alt="([^"]*)".*?<figcaption class="glyph-grid__caption">(.*?)</figcaption>', page):
        evo.append({"字体": _strip_tags(m.group(3)) or m.group(2), "img": m.group(1)})
    if evo:
        out["字源字形"] = evo[:12]

    # --- 音韵方言
    m = re.search(r"(?s)<h3[^>]*>音韵方言</h3>(.*?)(?=<details|</div>\s*</div>)", page)
    if m:
        yy = _strip_tags(m.group(1))
        if yy:
            out["音韵方言"] = yy[:2000]

    parsed_keys = set(out) - {"source", "char", "url"}
    if not parsed_keys:
        out["error"] = ("未从页面解析到释义字段（可能页面改版、触发访问验证，或该字/词无此页）；"
                        "请核对原页：" + out["url"])
    return out


# ------------------------------------------------------------------ 3. 本地补充

def lookup_shuowen(char: str) -> dict | None:
    global _shuowen_cache
    if _shuowen_cache is None:
        idx: dict[str, dict] = {}
        if SHUOWEN_DIR.exists():
            for p in SHUOWEN_DIR.glob("*.json"):
                try:
                    d = json.loads(p.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    continue
                if isinstance(d, dict) and d.get("wordhead"):
                    idx.setdefault(d["wordhead"], d)
        _shuowen_cache = idx
    d = _shuowen_cache.get(char)
    if d:
        return {
            "source": "说文解字 (shuowen.org)",
            "wordhead": d.get("wordhead"),
            "explanation": d.get("explanation"),
            "pronunciation": d.get("pronunciation"),
            "radical": d.get("radical"),
            "components": d.get("components"),
            "duan_notes": [n.get("explanation", "") for n in d.get("duan_notes", [])][:4],
        }
    return None


_shuowen_cache: dict[str, dict] | None = None
_xinhua_cache: dict[str, dict] | None = None
_json_cache: dict[str, object] = {}


def _load_asset_json(path: Path):
    """按路径缓存只读 JSON，避免同一进程多次查询重复加载大文件。"""
    key = str(path)
    if key not in _json_cache:
        _json_cache[key] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    return _json_cache[key]


def lookup_xinhua(char: str) -> dict | None:
    global _xinhua_cache
    if _xinhua_cache is None:
        recs = _load_asset_json(XINHUA_DIR / "word.json") or []
        _xinhua_cache = {r["word"]: r for r in recs
                         if isinstance(r, dict) and isinstance(r.get("word"), str)}
    r = _xinhua_cache.get(char)
    if r:
        return {
            "source": "新华字典 (pwxcoo/chinese-xinhua)",
            "word": char,
            "pinyin": r.get("pinyin"),
            "radicals": r.get("radicals"),
            "strokes": r.get("strokes"),
            "explanation": (r.get("explanation") or "")[:1500],
        }
    return None


def lookup_rhyme(char: str) -> dict | None:
    """从 Word_Explain / Ci_Word_Tune / Pingshui_Rhyme 汇总该字的古义、平仄、韵部。"""
    out: dict = {"source": "chinese_word_rhyme"}
    hit = False
    wt = RHYME_DIR / "Word_Tune.json"
    d = _load_asset_json(wt)
    if isinstance(d, dict):
        if char in d:
            out["平仄"] = d[char]
            hit = True
    cwt = RHYME_DIR / "Ci_Word_Tune.json"
    d = _load_asset_json(cwt)
    if isinstance(d, dict):
        if char in d:
            out["词林正韵"] = d[char]
            hit = True
    pr = RHYME_DIR / "Pingshui_Rhyme.json"
    d = _load_asset_json(pr)
    if isinstance(d, dict):
        for sheng, bu in d.items():
            for bu_name, chars in bu.items():
                if char in chars:
                    out.setdefault("平水韵", []).append(f"{sheng}·{bu_name}")
                    hit = True
    we = RHYME_DIR / "Word_Explain.json"
    d = _load_asset_json(we)
    if isinstance(d, dict):
        if char in d:
            out["字义"] = d[char]
            hit = True
    return out if hit else None


# ------------------------------------------------------------------ 汇总

def lookup(char: str, sources: list[str], allow_network: bool = True) -> dict:
    result: dict = {"char": char, "sources": {}}
    for s in sources:
        if s == "guhanyu":
            r = lookup_guhanyu(char)
            if r:
                result["sources"]["guhanyu"] = r
        elif s == "zdic":
            if not allow_network:
                result["sources"]["zdic"] = {"skipped": "offline mode"}
            else:
                result["sources"]["zdic"] = lookup_zdic(char)
        elif s == "shuowen":
            r = lookup_shuowen(char)
            if r:
                result["sources"]["shuowen"] = r
        elif s == "xinhua":
            r = lookup_xinhua(char)
            if r:
                result["sources"]["xinhua"] = r
        elif s == "rhyme":
            r = lookup_rhyme(char)
            if r:
                result["sources"]["rhyme"] = r
    return result


def render_human(res: dict) -> str:
    lines = [f"═══ 训诂 · 词义参考 ── 「{res['char']}」 ═══", ""]
    src = res["sources"]

    g = src.get("guhanyu")
    if g and "senses" in g:
        lines.append("【1】《古汉语常用字字典》  词义主干 / 古义 / 书证")
        for s in g["senses"]:
            head = f"  {s['reading']} " if s["reading"] else "  "
            pos = f"〈{s['pos']}〉" if s["pos"] else ""
            lines.append(f"{head}{pos}{s['text']}")
        lines.append("")
    elif g and "error" in g:
        lines.append(f"【1】guhanyu: {g['error']}")
        lines.append("")

    z = src.get("zdic")
    if z and z.get("skipped"):
        lines.append("【2】汉典 zdic.net：离线模式已跳过在线查询")
        lines.append("")
    elif z and z.get("error"):
        lines.append(f"【2】汉典 zdic.net：{z['error']}")
        lines.append("")
    elif z:
        lines.append("【2】汉典 zdic.net  字形 / 康熙 / 说文注 / 字源")
        if z.get("字形"):
            lines.append("  ▸ 字形：" + "  ".join(f"{k}={v}" for k, v in z["字形"].items()))
        if z.get("说文解字注"):
            sw = z["说文解字注"]
            if sw.get("说文原文"):
                lines.append("  ▸ 说文：" + sw["说文原文"])
            if sw.get("段玉裁注"):
                lines.append("  ▸ 段注：" + sw["段玉裁注"][:600])
        if z.get("康熙字典"):
            lines.append("  ▸ 康熙字典：" + z["康熙字典"][:1200])
        if z.get("字源字形"):
            lines.append("  ▸ 字形演化：" + " / ".join(e["字体"] for e in z["字源字形"]))
        if z.get("音韵方言"):
            lines.append("  ▸ 音韵方言：" + z["音韵方言"][:600])
        lines.append("")

    sw = src.get("shuowen")
    if sw:
        lines.append("【3】说文解字 (shuowen.org, 本地)")
        lines.append(f"  原文：{sw.get('explanation')}")
        lines.append(f"  反切：{sw.get('pronunciation')}   部首：{sw.get('radical')}   构件：{sw.get('components')}")
        for i, n in enumerate(sw.get("duan_notes", [])[:2], 1):
            lines.append(f"  段注{i}：{n[:300]}")
        lines.append("")

    x = src.get("xinhua")
    if x:
        lines.append("【4】新华字典（现代字典释义，作对照参考；拟古词义应以古汉语字典与书证为准）")
        lines.append(f"  {x.get('pinyin')}  部首{x.get('radicals')}  {x.get('strokes')}画")
        lines.append("  " + (x.get("explanation") or "")[:500])
        lines.append("")

    r = src.get("rhyme")
    if r:
        lines.append("【5】韵律属性（chinese_word_rhyme）")
        if r.get("平仄"):
            lines.append(f"  平仄：{r['平仄']}")
        if r.get("词林正韵"):
            lines.append(f"  词林正韵：{r['词林正韵']}")
        if r.get("平水韵"):
            lines.append(f"  平水韵：{'、'.join(r['平水韵'])}")
        if r.get("字义"):
            lines.append("  古义：" + json.dumps(r["字义"], ensure_ascii=False)[:600])
        lines.append("")

    if not src:
        lines.append("（未命中任何数据源。guhanyu/xinhua/shuowen 需先运行 fetch_data.py 拉取本地数据。）")
    return "\n".join(lines)


def main() -> int:
    valid_sources = {"guhanyu", "zdic", "shuowen", "xinhua", "rhyme"}
    ap = argparse.ArgumentParser(description="训诂 / 词义参考查询")
    ap.add_argument("char", help="要查的字或词")
    ap.add_argument("--sources", default="guhanyu,zdic,shuowen,xinhua,rhyme",
                    help="逗号分隔，可选 guhanyu,zdic,shuowen,xinhua,rhyme")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--no-network", action="store_true", help="离线模式，跳过汉典在线查询")
    args = ap.parse_args()

    sources = list(dict.fromkeys(s.strip() for s in args.sources.split(",") if s.strip()))
    bad = [s for s in sources if s not in valid_sources]
    if bad or not sources:
        ap.error("--sources 只能取 guhanyu,zdic,shuowen,xinhua,rhyme 的逗号分隔子集")
    res = lookup(args.char, sources, allow_network=not args.no_network)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(render_human(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())

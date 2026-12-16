#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 assets 里的古文语料导出为可阅读文库（TXT 保留原格式 / EPUB 带目录与超链接）。

设计原则
--------
1. **一字不改**。夹注、异体字、繁简、原书体例全部原样保留。
   与 skill 统计副本的区别：统计副本会剥离夹注，这里绝不剥。
2. **TXT 保原格式**。raw/ 下的 .txt 直接复制，不重新编码、不重排。
   只有 JSON 才做还原，还原时保留段落切分。
3. **EPUB 带真目录 + 锚点**。JSON 里有章节结构（chapter/title/author/section）
   的全部转成 EPUB，章节进 nav，条目进 spine，便于阅读器跳转。
4. **自适应字段**。JSON 结构不统一（paragraphs / content / 裸字符串数组），
   用统一的字段探测，不写死某个 key。

用法
----
    python scripts/build_library.py --out "<阅读文库目录>"
    python scripts/build_library.py --out DIR --only tang songci
    python scripts/build_library.py --out DIR --txt-only
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

# ─────────────────────────── 通用字段探测 ───────────────────────────

# 正文可能落在这些键上，按优先级探测
_TEXT_KEYS = ("paragraphs", "content", "text", "lines", "verse", "body")
# 标题类键（书名/篇名/词牌）
_TITLE_KEYS = ("title", "chapter", "rhythmic", "name", "book")
# 作者类键
_AUTHOR_KEYS = ("author", "poet", "writer")
# 分类/部类键
_SECTION_KEYS = ("section", "chapter", "division", "part", "chapter_name")


def pick(d: dict, keys) -> str:
    """从 dict 里按优先级取第一个非空字符串。"""
    for k in keys:
        v = d.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def extract_body(node) -> list[str]:
    """从任意 JSON 节点抽出正文段落列表。

    覆盖三种实际结构：
      - dict 带 paragraphs/content/content 列表
      - 裸字符串列表（全上古断代卷）
      - 嵌套 dict（再往下找一层）
    """
    if isinstance(node, str):
        return [node]
    if isinstance(node, list):
        out: list[str] = []
        for it in node:
            out.extend(extract_body(it))
        return out
    if isinstance(node, dict):
        for k in _TEXT_KEYS:
            if k in node:
                got = extract_body(node[k])
                if got:
                    return got
        # 兜底：把所有字符串值拼起来（极少走到）
        return [v for v in node.values() if isinstance(v, str) and v.strip()]
    return []


# ─────────────────────────── 文献目录 ───────────────────────────

# 每一项：(源相对 assets 路径, 文库子目录, 文库文件名, 说明)
# 目录名按「断代/体裁」组织，与已有文库的编号体例一致。
CATALOG: list[tuple[str, str, str, str]] = [
    # —— 01 先秦 ——
    ("classical/诗经.json", "01_先秦/韵文", "诗经", "305 篇，含国风/雅/颂分类"),
    ("classical/楚辞.json", "01_先秦/韵文", "楚辞", "屈原等，含作者与章节"),
    ("classical/论语.json", "01_先秦/诸子", "论语", "20 篇，按篇分章"),
    ("classical/孟子.json", "01_先秦/诸子", "孟子", "14 卷，按篇分章"),
    ("classical/大学.json", "01_先秦/四书", "大学", "朱熹章句本"),
    ("classical/中庸.json", "01_先秦/四书", "中庸", "朱熹章句本"),
    # —— 05 汉魏 ——
    ("classical/曹操诗集.json", "05_汉魏/诗", "曹操诗集", "26 首，建安文学代表"),
    # —— 06 唐宋 ——
    ("poetry/唐诗三百首.json", "06_唐宋/诗", "唐诗三百首", "蘅塘退士选本，366 首"),
    ("poetry/宋词三百首.json", "06_唐宋/词", "宋词三百首", "280 首，含词牌"),
    # —— 07 元明清 ——
    ("poetry/元曲.json", "07_元明清/曲", "元曲", "11,057 首，含作者与朝代"),
    # —— 03 先秦汉魏六朝 断代散文（全上古十五集） ——
    ("classical/division/全上古三代文.json", "03_先秦汉魏六朝/全上古断代/01_上古三代", "全上古三代文", "上古三代"),
    ("classical/division/全秦文.json", "03_先秦汉魏六朝/全上古断代/02_秦", "全秦文", "秦"),
    ("classical/division/全汉文.json", "03_先秦汉魏六朝/全上古断代/03_西汉", "全汉文", "西汉"),
    ("classical/division/全后汉文.json", "03_先秦汉魏六朝/全上古断代/04_东汉", "全后汉文", "东汉"),
    ("classical/division/全三国文.json", "03_先秦汉魏六朝/全上古断代/05_三国", "全三国文", "三国"),
    ("classical/division/全晋文.json", "03_先秦汉魏六朝/全上古断代/06_两晋", "全晋文", "两晋"),
    ("classical/division/全宋文.json", "03_先秦汉魏六朝/全上古断代/07_刘宋", "全宋文", "刘宋"),
    ("classical/division/全齐文.json", "03_先秦汉魏六朝/全上古断代/08_南齐", "全齐文", "南齐"),
    ("classical/division/全粱文.json", "03_先秦汉魏六朝/全上古断代/09_梁", "全粱文", "梁"),
    ("classical/division/全陈文.json", "03_先秦汉魏六朝/全上古断代/10_陈", "全陈文", "陈"),
    ("classical/division/全后魏文.json", "03_先秦汉魏六朝/全上古断代/11_北魏", "全后魏文", "北魏"),
    ("classical/division/全北齐文.json", "03_先秦汉魏六朝/全上古断代/12_北齐", "全北齐文", "北齐"),
    ("classical/division/全后周文.json", "03_先秦汉魏六朝/全上古断代/13_北周", "全后周文", "北周"),
    ("classical/division/全隋文.json", "03_先秦汉魏六朝/全上古断代/14_隋", "全隋文", "隋"),
    ("classical/division/先唐文.json", "03_先秦汉魏六朝/全上古断代/15_先唐", "先唐文", "先唐"),
]

# 原文 TXT 直接复制（保留原格式，绝不改动）
RAW_COPY = [
    ("classical/raw/全上古三代秦汉三国六朝文.txt",
     "03_先秦汉魏六朝/散文总集", "全上古三代秦汉三国六朝文 严可均辑.txt"),
    ("classical/raw/六臣注文选.txt",
     "03_先秦汉魏六朝/总集", "六臣注文选.txt"),
    ("classical/raw/东汉文纪.txt",
     "03_先秦汉魏六朝/断代文纪", "东汉文纪.txt"),
    ("classical/raw/六朝文絜.txt",
     "03_先秦汉魏六朝/断代文纪", "六朝文絜.txt"),
]


# ─────────────────────────── TXT 渲染 ───────────────────────────

def render_txt(name: str, data, desc: str = "") -> str:
    """把 JSON 数据渲染成可读 TXT，段落结构保留。"""
    L: list[str] = []
    L.append(name)
    L.append("=" * 60)
    if desc:
        L.append(f"（{desc}）")
    L.append("")

    items = data if isinstance(data, list) else [data]
    for it in items:
        if isinstance(it, dict):
            title = pick(it, ("title", "chapter", "rhythmic"))
            author = pick(it, _AUTHOR_KEYS)
            section = pick(it, ("section",))
            if title:
                L.append("")
                L.append(f"【{title}】")
            meta = "　".join(x for x in (author, section) if x)
            if meta:
                L.append(f"— {meta} —")
            for p in extract_body(it):
                L.append(p)
                L.append("")
        else:
            body = extract_body(it)
            for p in body:
                L.append(p)
                L.append("")
    return "\n".join(L).rstrip() + "\n"


# ─────────────────────────── EPUB 构建 ───────────────────────────

_CSS = """\
body { font-family: serif; line-height: 1.75; margin: 1.2em; }
h1 { font-size: 1.5em; text-align: center; margin: 1.2em 0; }
h2 { font-size: 1.2em; margin: 1.4em 0 0.6em; border-left: 3px solid #999; padding-left: .5em; }
p  { text-indent: 2em; margin: .55em 0; }
.meta { color: #666; font-size: .9em; text-indent: 0; margin-bottom: 1em; }
.section { color: #888; font-size: .9em; text-indent: 0; }
"""


class Epub:
    """极简 EPUB 3 生成器：nav 目录 + 每章一个 xhtml。"""

    def __init__(self, title: str, author: str = "", desc: str = ""):
        self.title = title
        self.author = author or "佚名"
        self.desc = desc
        self.chapters: list[tuple[str, str, str]] = []  # (文件名, 章标题, xhtml)

    def add(self, heading: str, body_html: str, sub: str = "") -> None:
        cid = f"c{len(self.chapters):05d}"
        fn = f"{cid}.xhtml"
        sub_html = f'<p class="section">{html.escape(sub)}</p>' if sub else ""
        doc = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
            f"<head><title>{html.escape(heading)}</title>"
            '<link rel="stylesheet" type="text/css" href="style.css"/></head>'
            f'<body><h2>{html.escape(heading)}</h2>{sub_html}{body_html}</body></html>'
        )
        self.chapters.append((fn, heading, doc))

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        uid = f"urn:uuid:wenyan-{abs(hash(self.title)) & 0xFFFFFFFF:08x}"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            # mimetype 必须第一个且不压缩
            zi = zipfile.ZipInfo("mimetype")
            zi.compress_type = zipfile.ZIP_STORED
            z.writestr(zi, "application/epub+zip")

            z.writestr("META-INF/container.xml", (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                '<rootfiles><rootfile full-path="OEBPS/content.opf" '
                'media-type="application/oebps-package+xml"/></rootfiles></container>'
            ))
            z.writestr("OEBPS/style.css", _CSS)

            # nav 目录（含每章锚点）
            lisk = "".join(
                f'<li><a href="{fn}">{html.escape(t)}</a></li>' for fn, t, _ in self.chapters
            )
            z.writestr("OEBPS/nav.xhtml", (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<html xmlns="http://www.w3.org/1999/xhtml" '
                'xmlns:epub="http://www.idpf.org/2007/ops"><head><title>目录</title></head>'
                '<body><nav epub:type="toc" id="toc"><h1>目录</h1><ol>'
                f"{lisk}</ol></nav></body></html>"
            ))

            # 封面页
            z.writestr("OEBPS/title.xhtml", (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>封面</title>'
                '<link rel="stylesheet" type="text/css" href="style.css"/></head>'
                f"<body><h1>{html.escape(self.title)}</h1>"
                f'<p class="meta">{html.escape(self.author)}</p>'
                f'<p class="meta">{html.escape(self.desc)}</p></body></html>'
            ))

            for fn, _, doc in self.chapters:
                z.writestr(f"OEBPS/{fn}", doc)

            manifest = [
                '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '<item id="css" href="style.css" media-type="text/css"/>',
                '<item id="title" href="title.xhtml" media-type="application/xhtml+xml"/>',
            ]
            spine = ['<itemref idref="title"/>', '<itemref idref="nav"/>']
            for i, (fn, _, _) in enumerate(self.chapters):
                manifest.append(f'<item id="i{i}" href="{fn}" media-type="application/xhtml+xml"/>')
                spine.append(f'<itemref idref="i{i}"/>')

            z.writestr("OEBPS/content.opf", (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">'
                '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
                f'<dc:identifier id="uid">{uid}</dc:identifier>'
                f'<dc:title>{html.escape(self.title)}</dc:title>'
                f'<dc:creator>{html.escape(self.author)}</dc:creator>'
                '<dc:language>zh-Hant</dc:language>'
                '<meta property="dcterms:modified">2024-01-01T00:00:00Z</meta>'
                "</metadata><manifest>" + "".join(manifest) + "</manifest>"
                "<spine>" + "".join(spine) + "</spine></package>"
            ))


def _paras_html(paras: list[str]) -> str:
    return "".join(f"<p>{html.escape(p)}</p>" for p in paras if p.strip())


def json_to_epub(data, title: str, out: Path, desc: str = "") -> int:
    """JSON → EPUB。把每个条目分成一章，章节结构进目录。"""
    items = data if isinstance(data, list) else [data]
    ep = Epub(title, desc=desc)
    n = 0
    for it in items:
        if isinstance(it, dict):
            head = pick(it, ("title", "chapter", "rhythmic")) or f"第 {n + 1} 则"
            author = pick(it, _AUTHOR_KEYS)
            section = pick(it, ("section",))
            sub = "　".join(x for x in (author, section) if x)
            ep.add(head, _paras_html(extract_body(it)), sub)
        else:
            body = extract_body(it)
            if body:
                ep.add(f"第 {n + 1} 则", _paras_html(body))
        n += 1
    ep.write(out)
    return n


# ─────────────────────────── 唐诗 / 宋词 分片合并 ───────────────────────────

def merge_shards(pattern: str) -> tuple[list, list]:
    """把分片 JSON 合并成统一的条目列表。返回 (条目列表, 分片名列表)。"""
    files = sorted(ASSETS.glob(pattern))
    items, names = [], []
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"    ! 跳过 {f.name}: {e}", file=sys.stderr)
            continue
        if isinstance(d, list):
            items.extend(d)
            names.append(f.name)
    return items, names


def dedupe(items: list) -> list:
    """按（标题,作者,首句）去重——chinese-poetry 分片有重叠。"""
    seen, out = set(), []
    for it in items:
        if not isinstance(it, dict):
            out.append(it)
            continue
        body = extract_body(it)
        key = (pick(it, ("title", "rhythmic")), pick(it, _AUTHOR_KEYS),
               body[0][:24] if body else "")
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def write_paged_txt(items: list, title: str, out_dir: Path, per_page: int = 2000) -> list[Path]:
    """分卷 TXT：每 per_page 条一卷，避免单文件过大打不开。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    total = len(items)
    pages = (total + per_page - 1) // per_page
    for pi in range(pages):
        chunk = items[pi * per_page:(pi + 1) * per_page]
        L = [f"{title}　卷 {pi + 1}/{pages}",
             "=" * 60,
             f"（本卷 {len(chunk)} 条，全 {total} 条）", ""]
        for it in chunk:
            if isinstance(it, dict):
                t = pick(it, ("title", "rhythmic"))
                a = pick(it, _AUTHOR_KEYS)
                if t:
                    L.append(f"【{t}】" + (f"　{a}" if a else ""))
                body = extract_body(it)
                L.extend(body)
                L.append("")
            else:
                L.extend(extract_body(it))
                L.append("")
        p = out_dir / f"{title} 卷{pi + 1:02d}.txt"
        p.write_text("\n".join(L).rstrip() + "\n", encoding="utf-8")
        made.append(p)
    return made


# ─────────────────────────── 主流程 ───────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description="导出古文阅读文库")
    ap.add_argument("--out", required=True, help="文库根目录")
    ap.add_argument("--only", nargs="*", default=None,
                    help="只导出指定部分：classical tang songci raw")
    ap.add_argument("--txt-only", action="store_true", help="不生成 EPUB")
    ap.add_argument("--epub-min", type=int, default=3,
                    help="条目数少于此值时不生成 EPUB（默认 3）")
    a = ap.parse_args()

    out_root = Path(a.out)
    out_root.mkdir(parents=True, exist_ok=True)
    want = set(a.only) if a.only else {"classical", "tang", "songci", "raw"}
    stats: list[tuple[str, int, int]] = []   # (相对路径, 字节, 条目数)

    # ── 1. 常规 JSON → TXT + EPUB ──
    if "classical" in want:
        print("── 先秦诸子 / 韵文 / 选集 ──")
        for src, sub, name, desc in CATALOG:
            sp = ASSETS / src
            if not sp.exists():
                print(f"  ! 缺 {src}")
                continue
            data = json.loads(sp.read_text(encoding="utf-8"))
            od = out_root / sub
            od.mkdir(parents=True, exist_ok=True)

            tp = od / f"{name}.txt"
            tp.write_text(render_txt(name, data, desc), encoding="utf-8")
            stats.append((str(tp.relative_to(out_root)), tp.stat().st_size, 0))

            items = data if isinstance(data, list) else [data]
            if not a.txt_only and len(items) >= a.epub_min:
                ep = od / f"{name}.epub"
                n = json_to_epub(data, name, ep, desc)
                stats.append((str(ep.relative_to(out_root)), ep.stat().st_size, n))
                print(f"  ✓ {name:<20} TXT {tp.stat().st_size:>9,}B  EPUB {ep.stat().st_size:>9,}B  ({n} 章)")
            else:
                print(f"  ✓ {name:<20} TXT {tp.stat().st_size:>9,}B")

    # ── 2. 全唐诗 / 全宋词 ──
    for key, pattern, title, sub, desc in (
        ("tang", "poetry/tang/poet.tang.*.json", "全唐诗", "06_唐宋/诗", "清彭定求等编，全 5.7 万余首"),
        ("songci", "poetry/songci/ci.song.*.json", "全宋词", "06_唐宋/词", "唐圭璋编，全 2.1 万余首"),
    ):
        if key not in want:
            continue
        print(f"── {title} ──")
        raw, shards = merge_shards(pattern)
        items = dedupe(raw)
        print(f"  合并 {len(shards)} 片 → {len(raw)} 条，去重后 {len(items)} 条")

        od = out_root / sub
        pages = write_paged_txt(items, title, od)
        tot = sum(p.stat().st_size for p in pages)
        stats.append((f"{sub}/{title} 卷01..{len(pages):02d}.txt", tot, len(items)))
        print(f"  ✓ 分卷 TXT {len(pages)} 卷，{tot:,}B")

        if not a.txt_only:
            ep = od / f"{title}.epub"
            n = json_to_epub(items, title, ep, f"{desc}，共 {len(items)} 首")
            stats.append((f"{sub}/{title}.epub", ep.stat().st_size, n))
            print(f"  ✓ EPUB {ep.stat().st_size:,}B  ({n} 章)")

    # ── 3. 原文 TXT 直接复制（一字不改）──
    if "raw" in want:
        print("── 原文复制（保留原格式）──")
        for src, sub, fname in RAW_COPY:
            sp = ASSETS / src
            if not sp.exists():
                print(f"  ! 缺 {src}")
                continue
            od = out_root / sub
            od.mkdir(parents=True, exist_ok=True)
            dp = od / fname
            if sp.resolve() != dp.resolve():
                shutil.copy2(sp, dp)
            stats.append((str(dp.relative_to(out_root)), dp.stat().st_size, 0))
            print(f"  ✓ {fname:<44} {dp.stat().st_size:>12,}B")

    # ── 汇总 ──
    print("\n" + "=" * 72)
    tb = sum(s[1] for s in stats)
    print(f"产出 {len(stats)} 项，合计 {tb:,} 字节（{tb / 1048576:.1f} MB）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

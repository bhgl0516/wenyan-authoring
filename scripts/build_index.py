#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成古文阅读文库索引 `00_文库索引.md`。

从实际文件系统取数（大小 / 行数 / EPUB 章数），不手写表格 —— 手写的索引
一定会随文库增补而过时（上一版只列 14 种，实际已 90 种）。

用法：
    python scripts/build_index.py --root "<阅读文库目录>"
    python scripts/build_index.py --root "<阅读文库目录>" --check   # 只报差异
"""
from __future__ import annotations

import argparse
import re
import zipfile
from pathlib import Path

# 目录 → (分类名, 说明)。未列入的目录按原目录名归组。
GROUPS: dict[str, tuple[str, str]] = {
    "01_先秦": ("先秦", "韵文与诸子、四书"),
    "02_十三经": ("十三经", "五经、三礼、春秋三传、孝经、尔雅、说文及注疏"),
    "03_先秦汉魏六朝": ("先秦汉魏六朝", "总集、断代文纪、散文总集"),
    "04_史部": ("史部", "国语、战国策与前三史（史记含三家注本）"),
    "05_汉魏": ("汉魏", "建安诗"),
    "06_唐宋": ("唐宋", "全唐诗、全宋词、唐诗三百首、宋词三百首"),
    "07_元明清": ("元明清", "元曲"),
}

# 来源判定：按相对路径前缀精确判定。关键字匹配不可靠 —— 注疏本文件名含
# 「论语」「孟子」等字，会被误判成 chinese-poetry 选本；「诗经 白文」与
# 「诗经」同名不同源，也必须分开。故此处用显式路径表。
SOURCE_BY_PREFIX: list[tuple[str, str]] = [
    ("01_先秦/", "chinese-poetry/chinese-poetry"),
    ("05_汉魏/", "chinese-poetry/chinese-poetry"),
    ("06_唐宋/诗/全唐诗", "chinese-poetry/chinese-poetry"),
    ("06_唐宋/词/全宋词", "chinese-poetry/chinese-poetry"),
    ("06_唐宋/诗/唐诗三百首", "chinese-poetry/chinese-poetry"),
    ("06_唐宋/词/宋词三百首", "chinese-poetry/chinese-poetry"),
    ("07_元明清/曲/元曲", "chinese-poetry/chinese-poetry"),
    ("02_十三经/", "殆知阁 daizhigev20 · 儒藏/易藏"),
    ("03_先秦汉魏六朝/", "殆知阁 daizhigev20 · 集藏"),
    ("04_史部/", "殆知阁 daizhigev20 · 史藏"),
]

# 例外（文件名含关键字但来源不同）：路径 → 来源。优先于前缀表匹配。
SOURCE_EXCEPTIONS: list[tuple[str, str]] = [
    ("02_十三经/五经/诗经 白文.txt", "殆知阁 daizhigev20 · 儒藏/易藏"),
    ("01_先秦/韵文/诗经.txt", "chinese-poetry/chinese-poetry"),
]


def source_of(rel: str) -> str:
    for path, src in SOURCE_EXCEPTIONS:
        if rel == path:
            return src
    for prefix, src in SOURCE_BY_PREFIX:
        if rel.startswith(prefix):
            return src
    return "—"


def epub_chapters(e: Path) -> str:
    """读 EPUB 的 nav.xhtml 数章数。"""
    if not e.exists():
        return "—"
    try:
        with zipfile.ZipFile(e) as z:
            names = [n for n in z.namelist() if n.endswith("nav.xhtml")]
            if not names:
                return "?"
            nav = z.read(names[0]).decode("utf-8", "replace")
    except Exception:
        return "?"
    return str(len(re.findall(r"<li>", nav)))


def count_lines(p: Path) -> int:
    try:
        with p.open(encoding="utf-8", errors="replace") as f:
            return sum(1 for _ in f)
    except Exception:
        return 0


def kb(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def collect(root: Path) -> list[tuple[str, Path]]:
    items: list[tuple[str, Path]] = []
    for p in sorted(root.rglob("*.txt")):
        rel = p.relative_to(root).as_posix()
        if rel.startswith("00_") or "/00_" in rel:
            continue
        # _backup_residue/ 是清洗前的原件备份（2 个 txt），不是文库书目
        if rel.startswith("_backup_residue/") or "/_backup_residue/" in rel:
            continue
        items.append((rel, p))
    return items


def render(root: Path) -> str:
    items = collect(root)
    epub_n = sum(1 for _, p in items if p.with_suffix(".epub").exists())
    txt_bytes = sum(p.stat().st_size for _, p in items)
    ep_bytes = sum(p.with_suffix(".epub").stat().st_size
                   for _, p in items if p.with_suffix(".epub").exists())

    out: list[str] = []
    out.append("# 古文阅读文库")
    out.append("")
    out.append(f"共 **{len(items)}** 种原文，{kb(txt_bytes)}；"
               f"对应 EPUB **{epub_n}** 个，{kb(ep_bytes)}。")
    out.append("")
    out.append("> **原文备份，一字未改。** 辑校夹注、异体字、原书体例全部保留。")
    out.append("> 唯一的例外是剔除了 20 处网页抓取残渣（见文末「已知残缺」），"
               "原件留在 `_backup_residue/`。")
    out.append("> EPUB 由 `wenyan-authoring/scripts/build_classics_epub.py` 按各书体例切章，"
               "仅做切章与排版，不改动正文。")
    out.append("> 与 skill 用的统计副本（已剥离夹注、用于格律与仿写检测）不同，请勿混用。")
    out.append("")
    out.append("---")
    out.append("")

    # 按一级目录分组
    by_group: dict[str, list[tuple[str, Path]]] = {}
    for rel, p in items:
        top = rel.split("/")[0]
        by_group.setdefault(top, []).append((rel, p))

    for top in sorted(by_group):
        name, desc = GROUPS.get(top, (top, ""))
        group = by_group[top]
        gb = sum(p.stat().st_size for _, p in group)
        out.append(f"## {name}")
        out.append("")
        if desc:
            out.append(f"{desc}。{len(group)} 种，{kb(gb)}。")
            out.append("")
        out.append("| 文件 | 大小 | 行数 | EPUB 章 | 来源 |")
        out.append("|---|---:|---:|---:|---|")
        for rel, p in group:
            short = rel.split("/", 1)[1] if "/" in rel else rel
            out.append(
                f"| {short} | {kb(p.stat().st_size)} | {count_lines(p):,} | "
                f"{epub_chapters(p.with_suffix('.epub'))} | {source_of(rel)} |"
            )
        out.append("")

    out.append("---")
    out.append("")
    out.append("## 阅读顺序建议")
    out.append("")
    out.append("**先秦**：`01_先秦/韵文/`（诗经、楚辞）→ `01_先秦/诸子/`（论语、孟子）"
               "→ `01_先秦/四书/`")
    out.append("")
    out.append("**经学**：`02_十三经/五经/` 立骨 → `02_十三经/注疏/` 看汉唐注疏"
               "→ `02_十三经/三礼/` 究礼制")
    out.append("")
    out.append("**汉魏六朝**：`03_先秦汉魏六朝/总集/六臣注文选`（六十卷，唐前文章精华）"
               "→ `断代文纪/东汉文纪` → `散文总集/全上古三代秦汉三国六朝文`"
               "（746 卷，按朝代分十五集，可当断代标本读）")
    out.append("")
    out.append("**诗词**：`06_唐宋/诗/全唐诗` 与 `06_唐宋/词/全宋词` 是断代全集，"
               "宜按卷择读，不宜通读；`唐诗三百首`/`宋词三百首` 是先精后博的入口。")
    out.append("")
    out.append("**曲**：`07_元明清/曲/元曲`")
    out.append("")
    out.append("---")
    out.append("")
    out.append("## 数据来源")
    out.append("")
    out.append("- **chinese-poetry/chinese-poetry**：先秦至宋的核心韵文选本，"
               "含作者、朝代、体裁标签等结构化字段")
    out.append("- **殆知阁 daizhigev20**：经部与集部的大型文集，含辑校夹注与四库体例")
    out.append("")
    out.append("## 已知残缺（源数据如此，非切章所致）")
    out.append("")
    out.append("| 书 | 残缺 | 影响 |")
    out.append("|---|---|---|")
    out.append("| 史记（白文本） | 正文缺 18 卷卷题（卷十二、十七、三十四、三十八、"
               "四十三、四十四、四十八、五十七、六十二、七十二、七十九、八十、"
               "八十六、八十九、九十五、一百、一百七、一百三十） | 这些卷正文完整，"
               "但无卷题行，EPUB 里并入上一卷末。目录 130 行齐全 |")
    out.append("| 后汉书 | 正文缺卷四十六卷题（郭陈列传） | 同上，并入卷四十五末 |")
    out.append("| 史记（白文本） | 十表正文仅存「（表略）」标记 | 表体例在纯文本中无法承载，"
               "需查三家注本或原书 |")
    out.append("| 汉书 | 八表正文简略 | 同上 |")
    out.append("| 国语、春秋左传 | 原文件是网页按页抓取拼接，已剔除 20 处分页导航"
               "（「上一页 回目录 下一页」「新闻 网页 贴吧…」） | 剔除后卷五卷题"
               "才能独立成行；原件在 `_backup_residue/` |")
    out.append("")
    out.append("## 再生成")
    out.append("")
    out.append("```powershell")
    out.append("$env:PYTHONIOENCODING='utf-8'")
    out.append('$LibraryRoot = "<你的阅读文库目录>"')
    out.append('# 在 skill 根目录运行；补全缺失的 EPUB（已有则跳过）')
    out.append('python scripts\\build_classics_epub.py --src "$LibraryRoot"')
    out.append('# 只审计章数，不写文件')
    out.append('python scripts\\build_classics_epub.py --src "$LibraryRoot" --audit')
    out.append('# 重写本索引')
    out.append('python scripts\\build_index.py --root "$LibraryRoot"')
    out.append("```")
    out.append("")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="生成文库索引")
    ap.add_argument("--root", required=True, help="文库根目录")
    ap.add_argument("--out", default="00_文库索引.md", help="输出文件名")
    ap.add_argument("--check", action="store_true", help="只报告是否与现有索引一致")
    a = ap.parse_args()

    root = Path(a.root).expanduser().resolve()
    if not root.is_dir():
        raise SystemExit(f"目录不存在：{root}")

    text = render(root)
    dest = root / a.out
    if a.check:
        old = dest.read_text(encoding="utf-8") if dest.exists() else ""
        print("一致" if old.strip() == text.strip() else "有差异")
        return 0
    dest.write_text(text, encoding="utf-8")
    print(f"已写入 {dest}（{len(text)} 字符）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

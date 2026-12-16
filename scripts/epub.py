#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""极简 EPUB 3 生成器：nav 目录 + 每章一个 xhtml + 全文检索页。"""
from __future__ import annotations

import html
import zipfile
from pathlib import Path

_CSS = """\
body { font-family: serif; line-height: 1.75; margin: 1.2em; }
h1 { font-size: 1.5em; text-align: center; margin: 1.2em 0; }
h2 { font-size: 1.15em; margin: 1.4em 0 0.6em; border-left: 3px solid #999;
     padding-left: .5em; }
p  { text-indent: 2em; margin: .5em 0; }
.meta { color: #666; font-size: .9em; text-indent: 0; margin-bottom: 1em; }
"""


class Epub:
    def __init__(self, title: str, author: str = "", desc: str = ""):
        self.title = title
        self.author = author or "佚名"
        self.desc = desc
        self.chapters: list[tuple[str, str, str]] = []   # (文件名, 章名, xhtml)

    def add(self, heading: str, body_html: str, sub: str = "") -> None:
        fn = f"c{len(self.chapters):05d}.xhtml"
        sub_html = f'<p class="meta">{html.escape(sub)}</p>' if sub else ""
        doc = (
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:epub="http://www.idpf.org/2007/ops">'
            f"<head><title>{html.escape(heading)}</title>"
            '<link rel="stylesheet" type="text/css" href="style.css"/></head>'
            f'<body><h2>{html.escape(heading)}</h2>{sub_html}{body_html}</body></html>'
        )
        self.chapters.append((fn, heading, doc))

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        uid = f"urn:uuid:wenyan-{abs(hash(self.title)) & 0xFFFFFFFF:08x}"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            zi = zipfile.ZipInfo("mimetype")
            zi.compress_type = zipfile.ZIP_STORED
            z.writestr(zi, "application/epub+zip")

            z.writestr("META-INF/container.xml", (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<container version="1.0" '
                'xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                '<rootfiles><rootfile full-path="OEBPS/content.opf" '
                'media-type="application/oebps-package+xml"/></rootfiles></container>'
            ))
            z.writestr("OEBPS/style.css", _CSS)

            lisk = "".join(
                f'<li><a href="{fn}">{html.escape(t)}</a></li>'
                for fn, t, _ in self.chapters
            )
            z.writestr("OEBPS/nav.xhtml", (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<html xmlns="http://www.w3.org/1999/xhtml" '
                'xmlns:epub="http://www.idpf.org/2007/ops">'
                '<head><title>目录</title></head>'
                '<body><nav epub:type="toc" id="toc"><h1>目录</h1><ol>'
                f"{lisk}</ol></nav></body></html>"
            ))

            z.writestr("OEBPS/title.xhtml", (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<html xmlns="http://www.w3.org/1999/xhtml">'
                '<head><title>封面</title>'
                '<link rel="stylesheet" type="text/css" href="style.css"/></head>'
                f"<body><h1>{html.escape(self.title)}</h1>"
                f'<p class="meta">{html.escape(self.author)}</p>'
                f'<p class="meta">{html.escape(self.desc)}</p></body></html>'
            ))

            for fn, _, doc in self.chapters:
                z.writestr(f"OEBPS/{fn}", doc)

            manifest = [
                '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml"'
                ' properties="nav"/>',
                '<item id="css" href="style.css" media-type="text/css"/>',
                '<item id="title" href="title.xhtml" media-type="application/xhtml+xml"/>',
            ]
            spine = ['<itemref idref="title"/>', '<itemref idref="nav"/>']
            for i, (fn, _, _) in enumerate(self.chapters):
                manifest.append(
                    f'<item id="i{i}" href="{fn}" media-type="application/xhtml+xml"/>')
                spine.append(f'<itemref idref="i{i}"/>')

            z.writestr("OEBPS/content.opf", (
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
                'unique-identifier="uid">'
                '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
                f'<dc:identifier id="uid">{uid}</dc:identifier>'
                f'<dc:title>{html.escape(self.title)}</dc:title>'
                f'<dc:creator>{html.escape(self.author)}</dc:creator>'
                '<dc:language>zh-Hant</dc:language>'
                '<meta property="dcterms:modified">2024-01-01T00:00:00Z</meta>'
                "</metadata><manifest>" + "".join(manifest) + "</manifest>"
                "<spine>" + "".join(spine) + "</spine></package>"
            ))

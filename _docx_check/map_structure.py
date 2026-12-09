# -*- coding: utf-8 -*-
"""Full structural map: every paragraph's style, page-break-before flag, and text.
Used to plan Heading-style tagging, section split, and TOC field."""
import docx, io
from docx.oxml.ns import qn

d = docx.Document('_docx_check/work.docx')
body = d.element.body

out = []
idx = -1
page_no = 1  # estimated page (roman front matter then arabic); just count breaks
for child in body.iterchildren():
    if child.tag == qn('w:p'):
        idx += 1
        pPr = child.find(qn('w:pPr'))
        pbb = pPr is not None and pPr.find(qn('w:pageBreakBefore')) is not None
        brs = child.findall('.//' + qn('w:br'))
        has_pagebr = any(b.get(qn('w:type')) == 'page' for b in brs)
        sect = pPr is not None and pPr.find(qn('w:sectPr')) is not None
        from docx.text.paragraph import Paragraph
        p = Paragraph(child, d)
        txt = p.text.strip()
        flags = []
        if pbb: flags.append('PBB')
        if has_pagebr: flags.append('BR')
        if sect: flags.append('SECT')
        # is it a heading candidate? (short, bold, matches known)
        is_bold_all = txt and all((r.bold for r in p.runs if r.text.strip()))
        tag = 'H' if is_bold_all and len(txt) < 60 else ''
        out.append("[%3d]%-6s%-5s %r" % (idx, ','.join(flags), tag, txt[:70]))

with io.open('_docx_check/map.txt', 'w', encoding='utf-8') as f:
    f.write("\n".join(out))
print("wrote", len(out), "paragraph entries to _docx_check/map.txt")

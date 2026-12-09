# -*- coding: utf-8 -*-
"""Analyze TOC paragraphs, section/page-numbering, and footer of the docx."""
import docx, io
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

d = docx.Document('market_rental.docx')

print("=== SECTIONS ===")
for i, sec in enumerate(d.sections):
    print("Section %d: start_type=%s" % (i, sec.start_type))
    # page number format / restart
    sectPr = sec._sectPr
    pgNumType = sectPr.find(qn('w:pgNumType'))
    if pgNumType is not None:
        print("   pgNumType:", dict(pgNumType.attrib))
    else:
        print("   pgNumType: (none)")
    # footer linkage
    for ref_name in ['footerReference', 'headerReference']:
        for ref in sectPr.findall(qn('w:' + ref_name)):
            print("   %s type=%s rId=%s" % (ref_name, ref.get(qn('w:type')), ref.get(qn('r:id'))))

print()
print("=== TOC PARAGRAPHS (24..67) ===")
for i in range(24, 68):
    p = d.paragraphs[i]
    txt = p.text
    if txt.strip():
        # tab stops + alignment
        pf = p.paragraph_format
        print("[%d] align=%s | %r" % (i, pf.alignment, txt[:95]))

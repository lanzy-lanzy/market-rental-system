# -*- coding: utf-8 -*-
import docx
from docx.oxml.ns import qn
d = docx.Document('_docx_check/work.docx')

print("=== Heading styles present ===")
for s in d.styles:
    if 'Heading' in s.name or s.name in ('Title', 'Caption', 'Normal'):
        try:
            f = s.font
            print("  %-12s type=%s font=%s size=%s bold=%s color=%s" % (
                s.name, s.type, f.name, f.size.pt if f.size else None, f.bold,
                f.color.rgb if (f.color and f.color.type is not None) else None))
        except Exception as e:
            print("  ", s.name, "err", e)

print()
print("=== settings.xml has updateFields? ===")
settings = d.settings.element
print("  updateFields:", settings.find(qn('w:updateFields')) is not None)
print()
print("=== body-level sectPr children ===")
sectPr = d.element.body.find(qn('w:sectPr'))
for c in sectPr:
    print("  ", c.tag.split('}')[-1], dict((k.split('}')[-1], v) for k, v in c.attrib.items()))

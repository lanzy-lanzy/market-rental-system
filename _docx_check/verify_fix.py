# -*- coding: utf-8 -*-
import docx, io
from docx.oxml.ns import qn
d = docx.Document('_docx_check/work.docx')

print("=== SECTIONS ===")
for i, sec in enumerate(d.sections):
    sectPr = sec._sectPr
    pgnum = sectPr.find(qn('w:pgNumType'))
    t = sectPr.find(qn('w:type'))
    print("Section %d: type=%s pgNumType=%s footer_linked=%s" % (
        i, t.get(qn('w:val')) if t is not None else 'nextPage(default)',
        dict(pgnum.attrib) if pgnum is not None else None,
        sec.footer.is_linked_to_previous))

print()
print("=== FOOTER CONTENT (section 0) ===")
for p in d.sections[0].footer.paragraphs:
    print("  text=%r" % p.text)
    print("  has PAGE field:", 'PAGE' in p._p.xml)

print()
print("=== HEADINGS (style=Heading*) ===")
for i, p in enumerate(d.paragraphs):
    if p.style.name.startswith('Heading'):
        print("  [%d] %s | %r" % (i, p.style.name, p.text[:55]))

print()
print("=== TOC / LOF FIELDS present ===")
body_xml = d.element.body.xml
print("  TOC field:", 'TOC \\o' in body_xml or 'TOC \\\\o' in body_xml or ' TOC ' in body_xml)
print("  count 'TOC ':", body_xml.count('TOC '))
print("  count 'Figure\"':", body_xml.count('Figure"'))
print("  updateFields:", d.settings.element.find(qn('w:updateFields')) is not None)

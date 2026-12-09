# -*- coding: utf-8 -*-
import docx
d = docx.Document(r"C:\Users\gerla\2026\market_rental_system\_docx_check\work.docx")
print("Paragraphs:", len(d.paragraphs))
print("Sections:", len(d.sections))
upd = d.settings.element.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}updateFields")
print("updateFields enabled:", upd is not None and upd.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val") == "true")
body = d.element.body.xml
print("TOC fields:", body.count("TOC "))
print("Figure TC fields:", body.count("TC "))
print("Total fldChar begin:", body.count("fldCharType=\"begin\""))
print("Footer build:", len(d.sections), "sections with footer; section0 footer text:",
      d.sections[0].footer.paragraphs[0].text[:40] if d.sections[0].footer.paragraphs else "NONE")
print()
print("--- Heading inventory ---")
from collections import Counter
cnt = Counter(p.style.name for p in d.paragraphs if p.style.name.startswith("Heading"))
for k, v in sorted(cnt.items()):
    print("  %s: %d" % (k, v))
print("  TOTAL headings:", sum(cnt.values()))

# -*- coding: utf-8 -*-
import docx, re
d = docx.Document('_docx_check/work.docx')
x = d.element.body.xml
print("TC fields:", x.count('TC '))
print("TOC fields:", x.count(' TOC '))
print()
print("=== Visible figure captions (in body) ===")
seen = set()
for p in d.paragraphs:
    t = p.text.strip()
    if re.match(r'^Figure 3\.\d', t) and 'TC' not in t:
        # exclude the explanatory sentences that merely start with 'Figure 3.x presents'
        if re.match(r'^Figure 3\.\d+[a-c]?: ', t) and len(t) < 90:
            if t not in seen:
                seen.add(t)
                print("  ", t, "| style:", p.style.name)

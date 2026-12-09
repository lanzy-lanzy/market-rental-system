# -*- coding: utf-8 -*-
import docx
d = docx.Document(r"C:\Users\gerla\2026\market_rental_system\market_rental.docx")
keys = ['Subsystem', 'Use Case Diagram', 'Tenant', 'Collector', 'Administrator']
for i, p in enumerate(d.paragraphs):
    t = p.text.strip()
    if any(k in t for k in keys):
        print(i, '|', p.style.name[:12], '|', repr(t[:72]))

# -*- coding: utf-8 -*-
"""Inspect heading formatting, LIST OF FIGURES, and title-page text."""
import docx, io
from docx.oxml.ns import qn

d = docx.Document('market_rental.docx')

def runinfo(p):
    out = []
    for r in p.runs:
        sz = r.font.size.pt if r.font.size else None
        out.append((r.text[:28], r.bold, r.italic, r.font.name, sz))
    return out

# Check key headings
targets = ['ABSTRACT', 'ACKNOWLEDGMENTS', 'DEDICATION', 'TABLE OF CONTENTS',
           'LIST OF FIGURES', 'CHAPTER I', 'CHAPTER II', 'CHAPTER III',
           'REFERENCES', 'Technical Background', 'Project Context',
           'Waterfall Model', 'Requirements Analysis', 'Class Diagram',
           'Use Case Diagrams', 'Synthesis', 'Foreign Studies']
print("=== HEADING FORMATTING ===")
for i, p in enumerate(d.paragraphs):
    t = p.text.strip()
    for tg in targets:
        if t.startswith(tg):
            pf = p.paragraph_format
            print("[%d] %r style=%s align=%s" % (i, t[:45], p.style.name, pf.alignment))
            for ri in runinfo(p)[:3]:
                print("      run:", ri)
            break

# Does LIST OF FIGURES section exist in the body (not TOC)?
print()
print("=== LIST OF FIGURES occurrences ===")
for i, p in enumerate(d.paragraphs):
    if 'LIST OF FIGURES' in p.text:
        print("  para", i, repr(p.text[:50]))

# Title page text (paragraphs before ABSTRACT, i.e., 0.. but ABSTRACT is at 0)
# Find first ~ lines that look like a title page. Print paragraphs 0 area raw.
print()
print("=== First 3 non-empty paragraphs (title area) ===")
cnt = 0
for i, p in enumerate(d.paragraphs):
    if p.text.strip():
        print("  [%d] %r" % (i, p.text[:80]))
        cnt += 1
    if cnt >= 3:
        break

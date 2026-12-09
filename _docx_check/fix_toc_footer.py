# -*- coding: utf-8 -*-
"""
Fix the Table of Contents and add a footer (title + page number) to the
research document, operating on a working copy.

- Tags real section headings with Heading 1/2/3 styles (kept Times New Roman
  12pt bold black so the look is unchanged) so a TOC field can be built.
- Replaces the stale, manually-typed TOC and List of Figures with auto-updating
  Word fields (TOC \\o "1-3" and a TC-based figure list).
- Splits front matter (lower-roman page numbers) from the body (arabic,
  restarting at 1) via a section break.
- Adds a footer with the document title (left) and "Page N" (right) to every
  page, and sets <w:updateFields> so Word refreshes the fields on open.
"""
import copy
import docx
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_TAB_ALIGNMENT

SRC = '_docx_check/work.docx'
FOOTER_TITLE = "Public Market Rental and Collection Management System"

d = docx.Document(SRC)
paras = d.paragraphs


def norm(s):
    return ' '.join(s.split()).strip()


def find_para(pred):
    for p in d.paragraphs:
        if pred(p.text):
            return p
    return None


# ---------------------------------------------------------------------------
# 1. Merge two-line chapter titles into a single Heading 1 line
# ---------------------------------------------------------------------------
chapter_merges = [
    ("CHAPTER I", "BACKGROUND OF THE STUDY", "CHAPTER I: BACKGROUND OF THE STUDY"),
    ("CHAPTER II", "REVIEW OF RELATED STUDIES AND SYSTEM",
     "CHAPTER II: REVIEW OF RELATED STUDIES AND SYSTEM"),
    ("CHAPTER III", "DESIGN AND METHODOLOGY", "CHAPTER III: DESIGN AND METHODOLOGY"),
]
for num, sub, merged in chapter_merges:
    pnum = find_para(lambda t, n=num: norm(t) == n)
    psub = find_para(lambda t, s=sub: norm(t) == s)
    if pnum is not None:
        # set the number paragraph text to the merged title
        for r in list(pnum.runs):
            r._r.getparent().remove(r._r)
        pnum.add_run(merged)
        if psub is not None:
            psub._p.getparent().remove(psub._p)
        print("merged chapter:", merged)


# ---------------------------------------------------------------------------
# 2. Tag headings with real Heading styles (formatting preserved per-run)
# ---------------------------------------------------------------------------
H1 = {
    'ABSTRACT', 'ACKNOWLEDGMENTS', 'DEDICATION', 'LIST OF FIGURES',
    'CHAPTER I: BACKGROUND OF THE STUDY',
    'CHAPTER II: REVIEW OF RELATED STUDIES AND SYSTEM',
    'CHAPTER III: DESIGN AND METHODOLOGY', 'REFERENCES',
}
H2 = {
    'Project Context', 'Purpose and Description', 'Objectives of the Study',
    'Scope and Limitations', 'Significance of the Study', 'Definition of Terms',
    'Technical Background', 'Hardware Specification', 'Software Specification',
    'Programming Environment', 'Related Studies',
    'Waterfall Model', 'Requirements Analysis', 'System Design',
    'Implementation', 'Testing', 'Deployment and Maintenance',
    'Sequence Diagram', 'Activity Diagram', 'Class Diagram', 'Use Case Diagrams',
    'Role-Based Access Control Model',
}
H3 = {
    'Foreign Studies', 'Local Studies', 'Synthesis',
    'Administrator Role Class Subsystem',
    'Market Collector Role Class Subsystem',
    'Tenant / Stallholder Role Class Subsystem',
    'Administrator Role Use Case Diagram',
    'Market Collector Role Use Case Diagram',
    'Tenant / Stallholder Role Use Case Diagram',
}


def style_heading(p, level):
    """Apply Heading N style but force Times New Roman 12pt bold black and keep
    the paragraph's existing alignment and spacing."""
    p.style = d.styles['Heading %d' % level]
    for r in p.runs:
        r.font.name = 'Times New Roman'
        r.font.size = Pt(12)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0, 0, 0)
        r.font.italic = False


# Body headings only (skip the TOC / List-of-Figures entry lines, which contain
# dot leaders). Tag from the first real heading onward.
started = False
for p in d.paragraphs:
    t = norm(p.text)
    if t == 'LIST OF FIGURES' and not started:
        # this is the List of Figures page heading (H1)
        style_heading(p, 1)
        continue
    if 'CHAPTER I: BACKGROUND' in t:
        started = True
    if not started:
        # front-matter section titles
        if t in H1:
            style_heading(p, 1)
        continue
    if t in H1:
        style_heading(p, 1)
    elif t in H3:
        style_heading(p, 3)
    elif t in H2:
        style_heading(p, 2)

print("headings tagged")


# ---------------------------------------------------------------------------
# 3. Replace the manual TOC and List of Figures entry lines with fields
# ---------------------------------------------------------------------------
def delete_paragraph(p):
    p._p.getparent().remove(p._p)


def find_all(pred):
    return [p for p in d.paragraphs if pred(p.text)]


def is_toc_entry(text):
    t = norm(text)
    if not t:
        return False
    # dot-leader lines, or the "Title .... Page" / "Figure .... Page" headers
    if '. . .' in t:
        return True
    if t.startswith('Title\t') or t.startswith('Figure\t'):
        return True
    return False


# The TOC block sits between the "TABLE OF CONTENTS" heading and the next page
# break; the List of Figures block sits between "LIST OF FIGURES" and its break.
# We remove the stale entry lines (and their two header lines) and insert a TOC
# field right after each section heading.


def insert_field_paragraph_after(anchor_p, instr, placeholder):
    """Create a paragraph containing a Word field with the given instruction
    text and a cached placeholder result, inserted after anchor_p."""
    xml = (
        '<w:p %s>'
        '<w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'
        '<w:r><w:instrText xml:space="preserve"> %s </w:instrText></w:r>'
        '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
        '<w:r><w:rPr><w:noProof/></w:rPr><w:t>%s</w:t></w:r>'
        '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
        '</w:p>' % (nsdecls('w'), instr, placeholder)
    )
    newp = parse_xml(xml)
    anchor_p._p.addnext(newp)
    from docx.text.paragraph import Paragraph
    return Paragraph(newp, anchor_p._parent)


# Remove stale TOC entries (between TABLE OF CONTENTS heading and the page break
# that precedes LIST OF FIGURES). Identify by locating the heading paragraph.
def clear_block_after_heading(heading_text, stop_text):
    paras = d.paragraphs
    h = None
    for i, p in enumerate(paras):
        if norm(p.text) == heading_text:
            h = (i, p)
            break
    if h is None:
        return None
    idx, hp = h
    # Delete every NON-EMPTY paragraph after the heading up to the stop text.
    # (Between "TABLE OF CONTENTS"/"LIST OF FIGURES" and the next section there
    # is only stale entry/header content; empty paragraphs are page breaks and
    # are preserved.)
    j = idx + 1
    while j < len(d.paragraphs):
        p = d.paragraphs[j]
        t = norm(p.text)
        if t == stop_text:
            break
        if t != '':
            delete_paragraph(p)
            continue
        j += 1
    return hp


toc_head = clear_block_after_heading('TABLE OF CONTENTS', 'LIST OF FIGURES')
lof_head = clear_block_after_heading('LIST OF FIGURES', 'CHAPTER I: BACKGROUND OF THE STUDY')

# Insert a real TOC field after the TABLE OF CONTENTS heading
if toc_head is not None:
    insert_field_paragraph_after(
        toc_head, 'TOC \\o "1-3" \\h \\z \\u',
        'Right-click and choose "Update Field" to build the table of contents.')
    print("TOC field inserted")

if lof_head is not None:
    insert_field_paragraph_after(
        lof_head, 'TOC \\h \\z \\f C \\l "1-1"',
        'Right-click and choose "Update Field" to build the list of figures.')
    print("LOF field inserted")


# ---------------------------------------------------------------------------
# 3b. Give each in-body figure caption a hidden TC field so the List of
#     Figures can be generated while preserving the original "Figure 3.x"
#     numbering. The visible caption text is left unchanged.
# ---------------------------------------------------------------------------
import re as _re

FIG_RE = _re.compile(r'^Figure\s+3\.\d+[a-c]?:')

for p in list(d.paragraphs):
    t = p.text.strip()
    if FIG_RE.match(t):
        # insert a hidden TC entry field carrying the full caption text and the
        # list-of-figures identifier "F" (level 1)
        tc_xml = (
            '<w:r %s><w:fldChar w:fldCharType="begin"/></w:r>'
            '<w:r %s><w:instrText xml:space="preserve"> TC "%s" \\f C \\l 1 </w:instrText></w:r>'
            '<w:r %s><w:fldChar w:fldCharType="end"/></w:r>'
        ) % (nsdecls('w'), nsdecls('w'), t.replace('"', "'"), nsdecls('w'))
        for frag in parse_xml('<w:wrap %s>%s</w:wrap>' % (nsdecls('w'), tc_xml)):
            p._p.append(frag)
print("figure captions given hidden TC fields for the List of Figures")




# ---------------------------------------------------------------------------
# 4. Split into two sections: front matter (roman) + body (arabic from 1)
# ---------------------------------------------------------------------------
# The body begins at "CHAPTER I: BACKGROUND OF THE STUDY". Insert a section
# break (next page) immediately before it.
body_start = find_para(lambda t: 'CHAPTER I: BACKGROUND' in norm(t))


def insert_section_break_before(p):
    """Give the paragraph a sectPr in its pPr so a new section starts here."""
    pPr = p._p.get_or_add_pPr()
    if pPr.find(qn('w:sectPr')) is not None:
        return
    # copy the body-level sectPr (page size/margins) for the new section
    body_sectPr = d.element.body.find(qn('w:sectPr'))
    new_sect = copy.deepcopy(body_sectPr)
    # front matter section: lower-roman numbering starting at i
    # (this new sectPr terminates the FRONT-MATTER section)
    for old in new_sect.findall(qn('w:pgNumType')):
        new_sect.remove(old)
    pgnum = parse_xml('<w:pgNumType %s w:fmt="lowerRoman" w:start="1"/>' % nsdecls('w'))
    # insert pgNumType after pgMar if present, else append
    new_sect.append(pgnum)
    # type = nextPage
    for old in new_sect.findall(qn('w:type')):
        new_sect.remove(old)
    new_sect.insert(0, parse_xml('<w:type %s w:val="nextPage"/>' % nsdecls('w')))
    pPr.append(new_sect)


if body_start is not None:
    insert_section_break_before(body_start)
    print("section break inserted before Chapter I")


# Configure the final (body) section: arabic numbering restarting at 1
body_sectPr = d.element.body.find(qn('w:sectPr'))
for old in body_sectPr.findall(qn('w:pgNumType')):
    body_sectPr.remove(old)
body_sectPr.append(parse_xml('<w:pgNumType %s w:fmt="decimal" w:start="1"/>' % nsdecls('w')))
print("body section set to arabic starting at 1")


# ---------------------------------------------------------------------------
# 5. Footer with document title (left) + page number (right), on all sections
# ---------------------------------------------------------------------------
def build_footer(section):
    footer = section.footer
    footer.is_linked_to_previous = False
    # clear existing paragraphs
    for fp in list(footer.paragraphs):
        delete_paragraph(fp)
    p = footer.add_paragraph()
    # tab stop at right margin (usable width 6.0")
    p.paragraph_format.tab_stops.add_tab_stop(Inches(6.0), WD_TAB_ALIGNMENT.RIGHT)
    # title run (left)
    r1 = p.add_run(FOOTER_TITLE)
    r1.font.name = 'Times New Roman'
    r1.font.size = Pt(9)
    r1.font.italic = True
    r1.font.color.rgb = RGBColor(0x40, 0x40, 0x40)
    # tab
    p.add_run('\t')
    # "Page " + PAGE field
    rp = p.add_run('Page ')
    rp.font.name = 'Times New Roman'
    rp.font.size = Pt(9)
    rp.font.color.rgb = RGBColor(0x40, 0x40, 0x40)
    # PAGE field runs
    fld_xml = (
        '<w:r %s><w:fldChar w:fldCharType="begin"/></w:r>'
        '<w:r %s><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
        '<w:r %s><w:fldChar w:fldCharType="separate"/></w:r>'
        '<w:r %s><w:rPr><w:noProof/></w:rPr><w:t>1</w:t></w:r>'
        '<w:r %s><w:fldChar w:fldCharType="end"/></w:r>'
    ) % tuple(nsdecls('w') for _ in range(5))
    for frag in parse_xml('<w:wrap %s>%s</w:wrap>' % (nsdecls('w'), fld_xml)):
        p._p.append(frag)


for section in d.sections:
    build_footer(section)
    # ensure footers are not "different first page"
    section.different_first_page_header_footer = False
print("footers built for %d section(s)" % len(d.sections))


# ---------------------------------------------------------------------------
# 6. Tell Word to update fields (TOC, LOF, PAGE) when the document opens
# ---------------------------------------------------------------------------
settings = d.settings.element
if settings.find(qn('w:updateFields')) is None:
    settings.append(parse_xml('<w:updateFields %s w:val="true"/>' % nsdecls('w')))
print("updateFields enabled")

d.save(SRC)
print("saved", SRC)




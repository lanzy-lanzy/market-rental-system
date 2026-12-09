# -*- coding: utf-8 -*-
"""Swap the 7 methodology diagrams in market_rental.docx with newly generated,
full-page PNGs. Each figure is resized to fill the usable page width and nearly
the full usable height (6.0 x 8.3 in) so it occupies its own page beneath the
existing page break that already precedes every figure. A backup is written
first."""
import shutil, os
import docx
from docx.shared import Inches
from docx.oxml.ns import qn

SRC = 'market_rental.docx'
BAK = '_docx_check/market_rental.backup.docx'
shutil.copyfile(SRC, BAK)

# inline-shape index -> new PNG (document order):
# 0 Waterfall, 1 Sequence, 2 Activity, 3 ClassAdmin, 4 ClassCollector,
# 5 ClassTenant, 6 UseCaseAdmin, 7 UseCaseCollector, 8 UseCaseTenant
REPLACE = {
    2: '_docx_check/gen/fig_activity.png',
    3: '_docx_check/gen/fig_class_admin.png',
    4: '_docx_check/gen/fig_class_collector.png',
    5: '_docx_check/gen/fig_class_tenant.png',
    6: '_docx_check/gen/fig_usecase_admin.png',
    7: '_docx_check/gen/fig_usecase_collector.png',
    8: '_docx_check/gen/fig_usecase_tenant.png',
}

# Usable area is 6.0 x 9.0 in. 6.0 x 8.3 leaves ~0.7 in for the caption line
# and paragraph spacing so the figure never spills onto a second page.
TARGET_W = Inches(6.0)
TARGET_H = Inches(8.3)

d = docx.Document(SRC)
shapes = d.inline_shapes
print("inline shapes:", len(shapes))

for idx, png in REPLACE.items():
    shp = shapes[idx]
    blip = shp._inline.graphic.graphicData.pic.blipFill.blip
    rId = blip.get(qn('r:embed'))
    image_part = d.part.related_parts[rId]
    with open(png, 'rb') as f:
        image_part._blob = f.read()
    shp.width = TARGET_W
    shp.height = TARGET_H
    print("replaced shape %d -> %-28s %.2f x %.2f in"
          % (idx, os.path.basename(png), shp.width.inches, shp.height.inches))

d.save(SRC)
print("saved", SRC)



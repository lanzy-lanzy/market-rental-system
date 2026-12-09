# -*- coding: utf-8 -*-
import os, shutil, sys

src = r"C:\Users\gerla\2026\market_rental_system\_docx_check\work.docx"
dst = r"C:\Users\gerla\2026\market_rental_system\market_rental.docx"
bak = r"C:\Users\gerla\2026\market_rental_system\market_rental.docx.bak"

# 1. Remove any pre-existing backup if present (skip if locked)
if os.path.exists(bak):
    os.remove(bak)
    print("removed existing backup")

# 2. Rename the locked original to backup
try:
    os.replace(dst, bak)   # atomic, requires free dst
    print("renamed original -> .bak")
except OSError as e:
    print("rename failed (file may be locked):", e)

# 3. Move the fixed working copy into place
try:
    shutil.move(src, dst)
    print("moved work.docx -> market_rental.docx")
except OSError as e:
    print("move failed:", e)

# 4. Report final state
print("--- final ---")
for f in (dst, bak):
    if os.path.exists(f):
        print(f, os.path.getsize(f))
    else:
        print(f, "MISSING")

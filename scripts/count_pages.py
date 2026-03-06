# -*- coding: utf-8 -*-
"""Count total pages across all textbook detail JSONs."""
import json, sys, io
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

details_dir = Path(r"D:\ai-project\teacher-ai\data\textbook_details")
total_pages = 0
books = []

for f in sorted(details_dir.glob("*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    pages = len(d.get("custom_properties", {}).get("preview", {}))
    tags = [t.get("tag_name", "") for t in d.get("tag_list", [])]
    total_pages += pages
    books.append((pages, f.stem, tags))
    print(f"  {pages:3d}p  {f.stem[:50]}")

print(f"\nTotal: {len(books)} books, {total_pages} pages")
avg = total_pages / len(books) if books else 0
print(f"Average: {avg:.0f} pages/book")
print(f"Est. image download: ~{total_pages * 1.5:.0f} MB ({total_pages} * ~1.5MB)")
print(f"Est. OCR time (CPU): ~{total_pages * 12:.0f} seconds ({total_pages * 12 / 3600:.1f} hours)")

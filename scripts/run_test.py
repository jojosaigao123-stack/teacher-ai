# -*- coding: utf-8 -*-
"""Quick test: process the first math textbook, first 5 pages."""

import sys, io, os
if not isinstance(sys.stdout, io.TextIOWrapper) or sys.stdout.encoding != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

os.environ["PYTHONIOENCODING"] = "utf-8"

from pathlib import Path

# Find the first math A textbook
details_dir = Path(r"D:\ai-project\teacher-ai\data\textbook_details")
for f in sorted(details_dir.glob("*.json")):
    if "A" in f.name and "必修" in f.name and "第一" in f.name and "数学" in f.name:
        print(f"Found: {f.name}")
        target = f
        break
else:
    # Fallback: just use the first file
    files = sorted(details_dir.glob("*.json"))
    print(f"Total files: {len(files)}")
    for f in files:
        print(f"  {f.name}")
    target = files[0]
    print(f"\nUsing: {target.name}")

# Import the pipeline
sys.path.insert(0, str(Path(__file__).parent))
from ingest_textbook_images import process_one_book

text = process_one_book(target, max_pages=5)

print(f"\n{'='*60}")
print(f"EXTRACTED TEXT (first 2000 chars):")
print(f"{'='*60}")
print(text[:2000])

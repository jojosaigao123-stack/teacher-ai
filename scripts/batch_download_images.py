# -*- coding: utf-8 -*-
"""Batch download all textbook page images (no OCR, just images)."""

import json
import os
import sys
import io
import re
import time
import requests
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
IMAGES_DIR = DATA_DIR / "textbook_images"
DETAILS_DIR = DATA_DIR / "textbook_details"

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def download_one(args):
    page_num, url, img_path = args
    if img_path.exists() and img_path.stat().st_size > 5000:
        return True
    for _ in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            if r.status_code == 200 and len(r.content) > 5000:
                img_path.write_bytes(r.content)
                return True
        except Exception:
            time.sleep(1)
    return False


def main():
    detail_files = sorted(DETAILS_DIR.glob("*.json"))
    print(f"Found {len(detail_files)} textbooks")

    total_downloaded = 0
    total_skipped = 0
    total_failed = 0

    for idx, f in enumerate(detail_files):
        d = json.loads(f.read_text(encoding="utf-8"))
        book_id = d.get("id", "unknown")
        previews = d.get("custom_properties", {}).get("preview", {})

        book_dir = IMAGES_DIR / book_id
        book_dir.mkdir(parents=True, exist_ok=True)

        tasks = []
        for key, url in previews.items():
            m = re.search(r"Slide(\d+)", key)
            if m:
                page_num = int(m.group(1))
                img_path = book_dir / f"page_{page_num:03d}.jpg"
                tasks.append((page_num, url, img_path))
        tasks.sort()

        already = sum(1 for _, _, p in tasks if p.exists() and p.stat().st_size > 5000)
        need = len(tasks) - already

        print(f"\n[{idx+1}/{len(detail_files)}] {f.stem[:60]}")
        print(f"  ID: {book_id}, Pages: {len(tasks)}, Already: {already}, Need: {need}")

        if need == 0:
            total_skipped += len(tasks)
            print("  All images already downloaded, skipping")
            continue

        ok = 0
        fail = 0
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = {executor.submit(download_one, t): t for t in tasks}
            for future in as_completed(futures):
                if future.result():
                    ok += 1
                else:
                    fail += 1

        total_downloaded += ok
        total_failed += fail
        print(f"  Downloaded: {ok}, Failed: {fail}")

    print(f"\n{'='*60}")
    print(f"Done! Downloaded: {total_downloaded}, Skipped: {total_skipped}, Failed: {total_failed}")
    print(f"Images saved to: {IMAGES_DIR}")


if __name__ == "__main__":
    main()

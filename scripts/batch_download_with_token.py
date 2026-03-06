# -*- coding: utf-8 -*-
"""
Batch download all 42 textbook PDFs using an access token.

Usage:
  1. Open https://basic.smartedu.cn/ in browser and login
  2. F12 -> Application -> Cookies -> copy the value of 'sso_token'
  3. Run: python batch_download_with_token.py <YOUR_TOKEN>

  Or set environment variable:
     set ACCESS_TOKEN=<YOUR_TOKEN>
     python batch_download_with_token.py
"""

import json
import os
import sys
import io
import time
import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DOWNLOAD_DIR = os.path.join(DATA_DIR, "textbooks")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Get token
token = os.getenv("ACCESS_TOKEN", "")
if len(sys.argv) > 1:
    token = sys.argv[1]

if not token:
    print("ERROR: No access token provided!")
    print()
    print("How to get your token:")
    print("  1. Open https://basic.smartedu.cn/ in Chrome/Edge")
    print("  2. Login with your account (free registration)")
    print("  3. Press F12 to open DevTools")
    print("  4. Go to Application tab -> Cookies -> basic.smartedu.cn")
    print("  5. Find 'sso_token' and copy its value")
    print()
    print("Then run:")
    print(f"  python {os.path.basename(__file__)} <YOUR_TOKEN>")
    sys.exit(1)

# Load textbook info
info_path = os.path.join(DATA_DIR, "textbook_download_info.json")
with open(info_path, "r", encoding="utf-8") as f:
    books = json.load(f)

print(f"{'='*60}")
print(f"  Batch PDF Downloader")
print(f"  Token: {token[:8]}...{token[-4:]}")
print(f"  Books: {len(books)}")
print(f"  Output: {DOWNLOAD_DIR}")
print(f"{'='*60}\n")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://basic.smartedu.cn/",
    "Origin": "https://basic.smartedu.cn",
    "x-nd-auth": f"MAC id={token}",
}

success = 0
failed = 0
skipped = 0

for i, book in enumerate(books):
    title = book["title"]
    safe = "".join(c if c.isalnum() or c in " _-()" else "_" for c in title)[:120]
    out_path = os.path.join(DOWNLOAD_DIR, safe + ".pdf")

    print(f"[{i+1}/{len(books)}] {title}")

    if os.path.exists(out_path) and os.path.getsize(out_path) > 100000:
        mb = os.path.getsize(out_path) / 1024 / 1024
        print(f"  SKIP (already exists, {mb:.1f} MB)")
        skipped += 1
        continue

    downloaded = False
    for pdf_url in book.get("pdf_urls", []):
        try:
            r = requests.get(pdf_url, headers=HEADERS, timeout=120, stream=True)
            if r.status_code == 200:
                cl = int(r.headers.get("content-length", "0"))
                if cl > 100000:
                    print(f"  Downloading {cl/1024/1024:.1f} MB...", end="", flush=True)
                    with open(out_path, "wb") as f:
                        for chunk in r.iter_content(65536):
                            f.write(chunk)
                    mb = os.path.getsize(out_path) / 1024 / 1024
                    print(f" OK ({mb:.1f} MB)")
                    downloaded = True
                    success += 1
                    break
            r.close()
        except Exception as e:
            print(f"  Error: {e}")
            continue

    if not downloaded:
        print(f"  FAILED - check token validity")
        failed += 1

    time.sleep(0.5)

print(f"\n{'='*60}")
print(f"  Results: {success} downloaded, {failed} failed, {skipped} skipped")
print(f"  Files in: {DOWNLOAD_DIR}")
print(f"{'='*60}")

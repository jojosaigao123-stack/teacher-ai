# -*- coding: utf-8 -*-
"""Download textbook PDFs via detail API."""

import json
import os
import sys
import time
import requests

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
DOWNLOAD_DIR = os.path.join(DATA_DIR, "textbooks")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://basic.smartedu.cn/",
}

with open(os.path.join(DATA_DIR, "found_textbooks.json"), "r", encoding="utf-8") as f:
    books = json.load(f)

print(f"Loaded {len(books)} textbooks")

# Try detail API to get PDF URLs
for i, book in enumerate(books[:5]):  # Test with first 5
    bid = book["id"]
    title = book["title"]
    print(f"\n[{i+1}] {title}")
    print(f"    ID: {bid}")

    # Try detail APIs
    detail_urls = [
        f"https://s-file-2.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/details/{bid}.json",
        f"https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/details/{bid}.json",
        f"https://s-file-2.ykt.cbern.com.cn/zxx/ndrv2/resources/tch_material/details/{bid}.json",
    ]

    for url in detail_urls:
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            print(f"    [{r.status_code}] {url.split('/')[-1][:30]}... ct={r.headers.get('content-type','?')[:30]}")
            if r.status_code == 200:
                detail = r.json()
                # Extract PDF info
                ti_items = detail.get("ti_items", [])
                custom = detail.get("custom_properties", {})
                print(f"    ti_items: {len(ti_items)}, custom keys: {list(custom.keys())[:5]}")
                for item in ti_items:
                    fmt = item.get("ti_format", "?")
                    storages = item.get("ti_storages", [])
                    print(f"    format={fmt}, storages={len(storages)}")
                    if storages and fmt == "pdf":
                        print(f"    PDF URL: {storages[0][:80]}...")

                        # Try downloading
                        safe = "".join(c if c.isalnum() or c in " _-()" else "_" for c in title)[:120]
                        out = os.path.join(DOWNLOAD_DIR, safe + ".pdf")
                        if os.path.exists(out) and os.path.getsize(out) > 100000:
                            print(f"    Already exists!")
                            break

                        pdf_r = requests.get(storages[0], headers=HEADERS, timeout=60, stream=True)
                        print(f"    PDF download: [{pdf_r.status_code}] ct={pdf_r.headers.get('content-type','?')[:30]} len={pdf_r.headers.get('content-length','?')}")
                        if pdf_r.status_code == 200:
                            cl = int(pdf_r.headers.get("content-length", "0"))
                            if cl > 100000:
                                with open(out, "wb") as f:
                                    for chunk in pdf_r.iter_content(65536):
                                        f.write(chunk)
                                print(f"    SAVED: {os.path.getsize(out)/1024/1024:.1f} MB")
                        pdf_r.close()
                break  # Only need one successful detail URL
        except Exception as e:
            print(f"    ERR: {type(e).__name__}: {e}")

print("\n\nDone!")
files = [f for f in os.listdir(DOWNLOAD_DIR) if f.endswith(".pdf")]
for f in files:
    size = os.path.getsize(os.path.join(DOWNLOAD_DIR, f)) / 1024 / 1024
    print(f"  {size:.1f} MB  {f}")

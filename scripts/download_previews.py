# -*- coding: utf-8 -*-
"""Download textbook preview images (publicly accessible) and save full detail JSON."""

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
DETAIL_DIR = os.path.join(DATA_DIR, "textbook_details")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)
os.makedirs(DETAIL_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://basic.smartedu.cn/",
}

with open(os.path.join(DATA_DIR, "found_textbooks.json"), "r", encoding="utf-8") as f:
    books = json.load(f)

print(f"Processing {len(books)} textbooks...\n")

results = []

for i, book in enumerate(books):
    bid = book["id"]
    title = book["title"]
    safe_name = "".join(c if c.isalnum() or c in " _-()" else "_" for c in title)[:120]
    print(f"[{i+1}/{len(books)}] {title}")

    # Get detail
    detail_url = f"https://s-file-2.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/details/{bid}.json"
    try:
        r = requests.get(detail_url, headers=HEADERS, timeout=15)
        if r.status_code != 200:
            print(f"  Detail failed: {r.status_code}")
            continue
        detail = r.json()
    except Exception as e:
        print(f"  Detail error: {e}")
        continue

    # Save detail JSON
    detail_path = os.path.join(DETAIL_DIR, f"{safe_name}.json")
    with open(detail_path, "w", encoding="utf-8") as f:
        json.dump(detail, f, ensure_ascii=False, indent=2)

    # Extract PDF URLs for later use (when we have a token)
    pdf_urls = []
    for item in detail.get("ti_items", []):
        if item.get("ti_format") == "pdf":
            pdf_urls = item.get("ti_storages", [])
            break

    # Extract preview images
    previews = detail.get("custom_properties", {}).get("preview", {})
    total_pages = len(previews)

    book_info = {
        "id": bid,
        "title": title,
        "pdf_urls": pdf_urls,
        "total_preview_pages": total_pages,
        "smartedu_url": f"https://basic.smartedu.cn/tchMaterial/detail?contentType=assets_document&contentId={bid}&catalogType=tchMaterial&subCatalog=tchMaterial",
    }
    results.append(book_info)
    print(f"  Pages: {total_pages}, PDF URLs: {len(pdf_urls)}")
    time.sleep(0.3)

# Save the complete info with real IDs and URLs
info_path = os.path.join(DATA_DIR, "textbook_download_info.json")
with open(info_path, "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)

print(f"\n{'='*60}")
print(f"Processed {len(results)} textbooks")
print(f"Detail JSONs saved to: {DETAIL_DIR}")
print(f"Download info saved to: {info_path}")
print(f"\nTo download PDFs, you need an access token from smartedu.cn")
print(f"Steps:")
print(f"  1. Login at https://basic.smartedu.cn/")
print(f"  2. F12 -> Console -> run:")
print(f'     document.cookie.match(/sso_token=([^;]+)/)?.[1]')
print(f"  3. Set environment variable:")
print(f"     set ACCESS_TOKEN=<your_token>")
print(f"  4. Run the download script with the token")
print(f"\nOr use tchMaterial-parser tool:")
print(f"  https://github.com/happycola233/tchMaterial-parser/releases")
print(f"\nSmartEdu URLs for manual download:")
for b in results[:10]:
    print(f"  {b['title'][:50]}")
    print(f"    {b['smartedu_url']}")

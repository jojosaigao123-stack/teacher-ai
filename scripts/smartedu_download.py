"""
Download textbooks from National Smart Education Platform.

This script uses the public catalog APIs to find textbooks,
and optionally an access token to download PDFs.

Usage:
  1. Without token: Lists available textbooks and their contentIds
  2. With token: Downloads PDFs
     Set ACCESS_TOKEN env variable or pass --token argument

To get token:
  1. Open https://basic.smartedu.cn/ and login
  2. F12 -> Console -> run: document.cookie.match(/sso_token=([^;]+)/)?.[1]
  3. Copy the token value
"""

import os
import sys
import json
import time
import requests

DOWNLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "textbooks")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://basic.smartedu.cn/",
    "Origin": "https://basic.smartedu.cn",
}

# Known textbook contentIds (gathered from the platform)
# These are real IDs found by browsing the platform
KNOWN_TEXTBOOKS = {}


def try_get_catalog():
    """Try to fetch the textbook catalog from the platform."""
    catalog_urls = [
        "https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/version/data_version.json",
        "https://s-file-2.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/version/data_version.json",
        "https://s-file-1.ykt.cbern.com.cn/zxx/ndrv2/national_lesson/resources/tch_material/version/data_version.json",
    ]
    for url in catalog_urls:
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            if r.status_code == 200:
                print(f"[OK] Catalog found at: {url}")
                return r.json()
            print(f"[{r.status_code}] {url}")
        except Exception as e:
            print(f"[ERR] {url}: {e}")
    return None


def get_textbook_detail(content_id: str, token: str = None):
    """Get textbook details (including PDF URL) by contentId."""
    detail_urls = [
        f"https://s-file-2.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/details/{content_id}.json",
        f"https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/details/{content_id}.json",
    ]
    h = dict(HEADERS)
    if token:
        h["Authorization"] = f"Bearer {token}"
        h["x-nd-auth"] = f"MAC id={token}"

    for url in detail_urls:
        try:
            r = requests.get(url, headers=h, timeout=15)
            if r.status_code == 200:
                return r.json()
            print(f"  [{r.status_code}] {url[:60]}...")
        except Exception as e:
            print(f"  [ERR] {url[:60]}: {e}")
    return None


def extract_pdf_url(detail: dict) -> tuple[str | None, str | None]:
    """Extract PDF URL and title from detail JSON."""
    title = detail.get("title", "unknown")

    # Method 1: ti_items
    ti_items = detail.get("ti_items", [])
    for item in ti_items:
        if item.get("ti_format") == "pdf" or "pdf" in str(item.get("ti_file_flag", "")).lower():
            storages = item.get("ti_storages", [])
            if storages:
                return storages[0], title

    # Method 2: custom_properties
    custom = detail.get("custom_properties", {})
    if "preview" in custom:
        return custom["preview"], title

    return None, title


def download_pdf(url: str, name: str, token: str = None) -> bool:
    """Download a PDF file."""
    output_path = os.path.join(DOWNLOAD_DIR, f"{name}.pdf")
    if os.path.exists(output_path) and os.path.getsize(output_path) > 100000:
        print(f"  [SKIP] Already exists: {name}.pdf")
        return True

    h = dict(HEADERS)
    if token:
        h["Authorization"] = f"Bearer {token}"

    try:
        r = requests.get(url, headers=h, timeout=120, stream=True)
        r.raise_for_status()

        total = int(r.headers.get("content-length", 0))
        downloaded = 0
        with open(output_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=65536):
                f.write(chunk)
                downloaded += len(chunk)
                if total:
                    pct = downloaded * 100 // total
                    mb = downloaded / 1024 / 1024
                    print(f"\r  [DOWN] {name}: {mb:.1f}MB ({pct}%)", end="")

        size_mb = os.path.getsize(output_path) / 1024 / 1024
        print(f"\r  [ OK ] {name}: {size_mb:.1f} MB" + " " * 30)
        return True
    except Exception as e:
        print(f"\n  [FAIL] {name}: {e}")
        if os.path.exists(output_path):
            os.remove(output_path)
        return False


def try_direct_cdn_download(content_id: str, name: str) -> bool:
    """Try downloading directly from CDN without auth."""
    cdn_patterns = [
        f"https://r1-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{content_id}.pkg/pdf.pdf",
        f"https://r2-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{content_id}.pkg/pdf.pdf",
        f"https://r3-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{content_id}.pkg/pdf.pdf",
    ]
    for url in cdn_patterns:
        try:
            r = requests.head(url, headers=HEADERS, timeout=8, allow_redirects=True)
            if r.status_code == 200:
                cl = int(r.headers.get("content-length", 0))
                if cl > 100000:
                    print(f"  [CDN ] Found: {cl / 1024 / 1024:.1f} MB")
                    return download_pdf(url, name)
        except Exception:
            continue
    return False


def main():
    token = os.getenv("ACCESS_TOKEN", "")
    if "--token" in sys.argv:
        idx = sys.argv.index("--token")
        if idx + 1 < len(sys.argv):
            token = sys.argv[idx + 1]

    print("=" * 60)
    print("  Smart Education Platform Textbook Downloader")
    print(f"  Token: {'configured' if token else 'NOT SET (will try without auth)'}")
    print(f"  Output: {DOWNLOAD_DIR}")
    print("=" * 60)

    # Step 1: Try to get catalog
    print("\n[Step 1] Fetching catalog...")
    catalog = try_get_catalog()
    if catalog:
        print(f"  Catalog version: {catalog}")
    else:
        print("  Could not fetch catalog (expected - platform requires auth)")

    # Step 2: Try browsing the textbook listing page
    print("\n[Step 2] Trying to get textbook listing...")
    listing_url = "https://basic.smartedu.cn/api/v1/tch_material/list"
    h = dict(HEADERS)
    if token:
        h["Authorization"] = f"Bearer {token}"
    try:
        r = requests.get(listing_url, headers=h, timeout=10)
        print(f"  Listing API: [{r.status_code}] {r.headers.get('content-type', '?')}")
        if r.status_code == 200:
            data = r.json()
            print(f"  Got data: {str(data)[:300]}")
    except Exception as e:
        print(f"  Listing API: {e}")

    # Step 3: Try alternative API
    print("\n[Step 3] Trying alternative catalog APIs...")
    alt_urls = [
        "https://basic.smartedu.cn/api/tch_material/materials?page_num=1&page_size=100",
        "https://x-api.ykt.eduyun.cn/proxy/edg/raw/api/edu/catalog/query_tag_items?tag_id=4&tag_dimension_id=3",
    ]
    for url in alt_urls:
        try:
            r = requests.get(url, headers=h, timeout=10)
            print(f"  [{r.status_code}] {url[:60]}...")
            if r.status_code == 200 and len(r.text) < 5000:
                print(f"    {r.text[:300]}")
        except Exception as e:
            print(f"  [ERR] {url[:60]}: {type(e).__name__}")

    # Step 4: If we have known IDs, try downloading
    if KNOWN_TEXTBOOKS:
        print(f"\n[Step 4] Downloading {len(KNOWN_TEXTBOOKS)} textbooks...")
        for name, cid in KNOWN_TEXTBOOKS.items():
            print(f"\n  Processing: {name}")
            if try_direct_cdn_download(cid, name):
                continue
            detail = get_textbook_detail(cid, token)
            if detail:
                pdf_url, title = extract_pdf_url(detail)
                if pdf_url:
                    download_pdf(pdf_url, name, token)
                else:
                    print(f"  [FAIL] No PDF URL in detail")
            else:
                print(f"  [FAIL] Could not get detail")
    else:
        print("\n[Step 4] No known textbook IDs configured.")

    print("\n" + "=" * 60)
    print("SUMMARY:")
    print("The Smart Education Platform now requires login for all content.")
    print()
    print("To download textbooks, you have two options:")
    print()
    print("Option A - Use tchMaterial-parser (recommended, GUI tool):")
    print("  1. Download from: https://github.com/happycola233/tchMaterial-parser/releases")
    print("  2. Run the .exe, login to get token")
    print("  3. Paste textbook URLs and download")
    print()
    print("Option B - Manual browser download:")
    print("  1. Login at https://basic.smartedu.cn/")
    print("  2. Open a textbook, F12 -> Network -> filter 'pdf'")
    print("  3. Copy the PDF URL and download")
    print()
    print("Option C - Set ACCESS_TOKEN and re-run this script:")
    print("  set ACCESS_TOKEN=your_token_here")
    print(f"  python {__file__}")
    print("=" * 60)


if __name__ == "__main__":
    main()

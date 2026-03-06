"""Parse textbook catalog and download PDFs."""

import json
import os
import sys
import time
import io
import requests

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
DOWNLOAD_DIR = os.path.join(DATA_DIR, "textbooks")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://basic.smartedu.cn/",
}


def load_catalog():
    path = os.path.join(DATA_DIR, "textbook_catalog.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_title(book):
    gt = book.get("global_title", {})
    return gt.get("zh-CN", gt.get("en", "unknown"))


def get_tags(book):
    tags = []
    for t in book.get("tag_list", []):
        name = t.get("tag_name", "")
        if name:
            tags.append(name)
    return tags


def filter_books(catalog, keywords=None, stage=None):
    """Filter books by keywords in title or tags."""
    results = []
    for book in catalog:
        title = get_title(book)
        tags = get_tags(book)
        all_text = title + " " + " ".join(tags)

        if keywords:
            if not all(k in all_text for k in keywords):
                continue
        if stage:
            if stage not in all_text:
                continue

        results.append({
            "id": book["id"],
            "title": title,
            "tags": tags,
            "preview": book.get("custom_properties", {}).get("preview", {}),
        })
    return results


def try_download_pdf(book_id, title):
    """Try to download PDF from CDN."""
    safe_name = title.replace("/", "_").replace("\\", "_").replace(":", "_")
    safe_name = safe_name.replace("*", "").replace("?", "").replace('"', "").replace("<", "").replace(">", "").replace("|", "")
    if len(safe_name) > 100:
        safe_name = safe_name[:100]
    output_path = os.path.join(DOWNLOAD_DIR, f"{safe_name}.pdf")

    if os.path.exists(output_path) and os.path.getsize(output_path) > 100000:
        size_mb = os.path.getsize(output_path) / 1024 / 1024
        print(f"    [SKIP] Already exists ({size_mb:.1f} MB)")
        return True

    cdn_patterns = [
        f"https://r1-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{book_id}.pkg/pdf.pdf",
        f"https://r2-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{book_id}.pkg/pdf.pdf",
        f"https://r1-ndr.ykt.cbern.com.cn/edu_product/esp/assets/{book_id}.pkg/pdf.pdf",
        f"https://r2-ndr.ykt.cbern.com.cn/edu_product/esp/assets/{book_id}.pkg/pdf.pdf",
    ]

    for url in cdn_patterns:
        try:
            r = requests.get(url, headers=HEADERS, timeout=60, stream=True)
            if r.status_code == 200:
                ct = r.headers.get("content-type", "")
                cl = int(r.headers.get("content-length", 0))
                if "pdf" in ct or cl > 500000:
                    print(f"    [DOWN] {cl / 1024 / 1024:.1f} MB from CDN...")
                    with open(output_path, "wb") as f:
                        for chunk in r.iter_content(65536):
                            f.write(chunk)
                    size_mb = os.path.getsize(output_path) / 1024 / 1024
                    print(f"    [ OK ] Saved: {safe_name}.pdf ({size_mb:.1f} MB)")
                    return True
            r.close()
        except Exception as e:
            continue

    print(f"    [FAIL] Could not download from CDN (auth required)")
    return False


def main():
    catalog = load_catalog()
    print(f"Loaded {len(catalog)} textbooks from catalog\n")

    # Show all unique tags to understand the structure
    all_tags = set()
    for book in catalog:
        for t in book.get("tag_list", []):
            all_tags.add(t.get("tag_name", ""))

    # Search for high school math
    search_sets = [
        ("高中数学 人教A版", ["人教A版", "数学"]),
        ("高中物理 人教版", ["人教版", "物理", "高中"]),
        ("高中化学 人教版", ["人教版", "化学", "高中"]),
        ("初中数学 人教版", ["人教版", "数学", "初中"]),
        ("高中语文 统编版", ["统编版", "语文", "高中"]),
        ("高中英语 人教版", ["人教版", "英语", "高中"]),
    ]

    all_found = []
    for label, keywords in search_sets:
        books = filter_books(catalog, keywords=keywords)
        print(f"\n{'='*60}")
        print(f"  {label}: found {len(books)} textbooks")
        print(f"{'='*60}")
        for b in books:
            print(f"  [{b['id'][:12]}...] {b['title']}")
            all_found.append(b)

    # Now try downloading all found books
    print(f"\n\n{'='*60}")
    print(f"  Attempting to download {len(all_found)} textbooks...")
    print(f"{'='*60}\n")

    success = 0
    failed = 0
    for b in all_found:
        print(f"  [{b['id'][:12]}] {b['title']}")
        if try_download_pdf(b["id"], b["title"]):
            success += 1
        else:
            failed += 1
        time.sleep(0.3)

    print(f"\n\nDone! Success: {success}, Failed: {failed}")
    print(f"Files saved to: {DOWNLOAD_DIR}")

    # Save found book list for reference
    found_path = os.path.join(DATA_DIR, "found_textbooks.json")
    with open(found_path, "w", encoding="utf-8") as f:
        json.dump(all_found, f, ensure_ascii=False, indent=2)
    print(f"Book list saved to: {found_path}")


if __name__ == "__main__":
    main()

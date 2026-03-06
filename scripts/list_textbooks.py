# -*- coding: utf-8 -*-
"""List textbooks from catalog and try to download them."""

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


def load_catalog():
    path = os.path.join(DATA_DIR, "textbook_catalog.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_title(book):
    gt = book.get("global_title", {})
    return gt.get("zh-CN", gt.get("en", "unknown"))


def get_tags(book):
    return [t.get("tag_name", "") for t in book.get("tag_list", []) if t.get("tag_name")]


def search_books(catalog, keywords):
    results = []
    for book in catalog:
        title = get_title(book)
        tags = get_tags(book)
        text = title + " " + " ".join(tags)
        if all(k in text for k in keywords):
            results.append({"id": book["id"], "title": title, "tags": tags})
    return results


def try_download(book_id, title):
    safe = "".join(c if c.isalnum() or c in " _-.()" else "_" for c in title)[:120]
    out = os.path.join(DOWNLOAD_DIR, safe + ".pdf")
    if os.path.exists(out) and os.path.getsize(out) > 100000:
        return "skip"

    urls = [
        f"https://r1-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{book_id}.pkg/pdf.pdf",
        f"https://r2-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{book_id}.pkg/pdf.pdf",
        f"https://r1-ndr.ykt.cbern.com.cn/edu_product/esp/assets/{book_id}.pkg/pdf.pdf",
    ]
    for url in urls:
        try:
            r = requests.get(url, headers=HEADERS, timeout=15, stream=True)
            ct = r.headers.get("content-type", "")
            cl = int(r.headers.get("content-length", "0"))
            if r.status_code == 200 and cl > 100000:
                with open(out, "wb") as f:
                    for chunk in r.iter_content(65536):
                        f.write(chunk)
                return "ok"
            r.close()
        except Exception:
            continue
    return "fail"


def main():
    catalog = load_catalog()

    searches = [
        ("High School Math (RenJiao A)", ["人教A版", "数学"]),
        ("High School Physics (RenJiao)", ["人教版", "物理", "高中"]),
        ("High School Chemistry (RenJiao)", ["人教版", "化学", "高中"]),
        ("Middle School Math (RenJiao)", ["人教版", "数学", "七年级"]),
        ("Middle School Math 8 (RenJiao)", ["人教版", "数学", "八年级"]),
        ("Middle School Math 9 (RenJiao)", ["人教版", "数学", "九年级"]),
        ("High School Chinese (TongBian)", ["统编版", "语文", "高中"]),
        ("High School English (RenJiao)", ["人教版", "英语", "高中"]),
    ]

    all_books = []
    report = []

    for label, kw in searches:
        books = search_books(catalog, kw)
        report.append(f"\n=== {label} ({len(books)} found) ===")
        for b in books:
            report.append(f"  {b['id'][:12]}  {b['title']}")
            all_books.append(b)

    # Save report
    report_text = "\n".join(report)
    report_path = os.path.join(DATA_DIR, "textbook_list.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report_text)

    # Save JSON
    json_path = os.path.join(DATA_DIR, "found_textbooks.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(all_books, f, ensure_ascii=False, indent=2)

    print(f"Found {len(all_books)} textbooks total", flush=True)
    print(f"List saved to: {report_path}", flush=True)
    print(f"JSON saved to: {json_path}", flush=True)

    # Try downloads
    print(f"\nAttempting downloads...", flush=True)
    stats = {"ok": 0, "fail": 0, "skip": 0}
    for b in all_books:
        result = try_download(b["id"], b["title"])
        stats[result] += 1
        symbol = {"ok": "+", "fail": "x", "skip": "-"}[result]
        print(f"  [{symbol}] {b['title'][:60]}", flush=True)
        if result == "ok":
            time.sleep(1)

    print(f"\nDone! OK={stats['ok']} Failed={stats['fail']} Skipped={stats['skip']}", flush=True)

    # Check what we got
    files = os.listdir(DOWNLOAD_DIR)
    pdfs = [f for f in files if f.endswith(".pdf")]
    if pdfs:
        print(f"\nDownloaded PDFs:", flush=True)
        for p in pdfs:
            size = os.path.getsize(os.path.join(DOWNLOAD_DIR, p)) / 1024 / 1024
            print(f"  {size:.1f} MB  {p}", flush=True)


if __name__ == "__main__":
    main()

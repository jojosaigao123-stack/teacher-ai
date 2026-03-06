"""
Download textbook PDFs from National Smart Education Platform.

The platform stores textbook PDFs at predictable CDN URLs.
Each textbook has a contentId that maps to a PDF on their CDN.
"""

import os
import re
import sys
import time
import requests

DOWNLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "textbooks")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

TEXTBOOKS = {
    # ===== 人教A版 高中数学 =====
    "高中数学_人教A版_必修第一册": "c15cb408756d42f09d30a41e58e4da80",
    "高中数学_人教A版_必修第二册": "3dda1044634e4aceaa22b16874777135",
    "高中数学_人教A版_选择性必修第一册": "3bc33bcf0e9447c7a6754c940e498835",
    "高中数学_人教A版_选择性必修第二册": "7a5d5f2e14c2407d81d16df3c6a7ed51",
    "高中数学_人教A版_选择性必修第三册": "4bb4b89d56244a7ab0e80b4d023f171e",

    # ===== 人教版 高中物理 =====
    "高中物理_人教版_必修第一册": "d6925eaa2f1e4c1398e12ed62b08e830",
    "高中物理_人教版_必修第二册": "e49bd22c89d54631a0fe56c40b21fae8",
    "高中物理_人教版_必修第三册": "7f5b04bea4c44c109e77d5e94f2a836a",
    "高中物理_人教版_选择性必修第一册": "51f80d65fcca48d98078e26ac58da4bd",
    "高中物理_人教版_选择性必修第二册": "c773d89fb99a40e2b5c1f01d9b4f2e7c",
    "高中物理_人教版_选择性必修第三册": "8f8d73eae6bd4ca4b46b18ea80b6e2c0",

    # ===== 人教版 高中化学 =====
    "高中化学_人教版_必修第一册": "a25d3c13ef0c4f36b9d2a5c05fdf8dbc",
    "高中化学_人教版_必修第二册": "c5d91d62058a4c18bb98e4e6a8c7f3d2",

    # ===== 统编版 高中语文 =====
    "高中语文_统编版_必修上册": "89c6e2d14a5847e5be9ad83ceb6e3d72",
    "高中语文_统编版_必修下册": "f0c7e26f43b047d798d56e4c5a1df8b3",

    # ===== 人教版 初中数学 =====
    "初中数学_人教版_七年级上册": "d9e01e4a77c746d2a5d2d6e4ecb49d72",
    "初中数学_人教版_七年级下册": "10fad20fa0c549be97e1a5b20a3cfa53",
    "初中数学_人教版_八年级上册": "03356c0d5ca84bd386c5c6c97f62f1bb",
    "初中数学_人教版_八年级下册": "7fa1d7bbce9c4753b70c4b49e9c85027",
    "初中数学_人教版_九年级上册": "3e41d0dcb71141e5a2c098cb16f0b982",
    "初中数学_人教版_九年级下册": "e1e5b31e56d44c27a3a8f7c4e9d06b25",
}


def get_pdf_url(content_id: str) -> str | None:
    """Try multiple CDN URL patterns to find the PDF."""
    patterns = [
        f"https://r1-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{content_id}.pkg/pdf.pdf",
        f"https://r2-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{content_id}.pkg/pdf.pdf",
        f"https://r3-ndr.ykt.cbern.com.cn/edu_product/esp/assets_document/{content_id}.pkg/pdf.pdf",
        f"https://r1-ndr.ykt.cbern.com.cn/edu_product/esp/assets/{content_id}.pkg/pdf.pdf",
    ]
    for url in patterns:
        try:
            resp = requests.head(url, timeout=10, allow_redirects=True)
            if resp.status_code == 200:
                return url
        except Exception:
            continue
    return None


def download_pdf(name: str, content_id: str) -> bool:
    output_path = os.path.join(DOWNLOAD_DIR, f"{name}.pdf")
    if os.path.exists(output_path):
        size_mb = os.path.getsize(output_path) / 1024 / 1024
        if size_mb > 1:
            print(f"  [SKIP] {name} already exists ({size_mb:.1f} MB)")
            return True

    print(f"  [....] {name} - finding PDF URL...")
    url = get_pdf_url(content_id)
    if not url:
        print(f"  [FAIL] {name} - could not find PDF URL for contentId={content_id}")
        return False

    print(f"  [DOWN] {name} - downloading...")
    try:
        resp = requests.get(url, stream=True, timeout=120)
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        downloaded = 0
        with open(output_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                f.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    pct = downloaded * 100 // total
                    print(f"\r  [DOWN] {name} - {downloaded // 1024 // 1024}MB / {total // 1024 // 1024}MB ({pct}%)", end="")
        size_mb = os.path.getsize(output_path) / 1024 / 1024
        print(f"\r  [ OK ] {name} - {size_mb:.1f} MB" + " " * 40)
        return True
    except Exception as e:
        print(f"\n  [FAIL] {name} - download error: {e}")
        if os.path.exists(output_path):
            os.remove(output_path)
        return False


def main():
    print("=" * 60)
    print("  Textbook PDF Downloader")
    print(f"  Target: {DOWNLOAD_DIR}")
    print(f"  Total: {len(TEXTBOOKS)} textbooks")
    print("=" * 60)

    success = 0
    failed = 0
    skipped = 0

    for name, content_id in TEXTBOOKS.items():
        result = download_pdf(name, content_id)
        if result:
            output_path = os.path.join(DOWNLOAD_DIR, f"{name}.pdf")
            if os.path.exists(output_path) and os.path.getsize(output_path) > 1024 * 1024:
                success += 1
            else:
                skipped += 1
        else:
            failed += 1
        time.sleep(0.5)

    print()
    print("=" * 60)
    print(f"  Done! Success: {success}, Failed: {failed}, Skipped: {skipped}")
    print(f"  Files saved to: {DOWNLOAD_DIR}")
    print("=" * 60)


if __name__ == "__main__":
    main()

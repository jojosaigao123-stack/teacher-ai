# -*- coding: utf-8 -*-
"""Test if textbook preview images are publicly accessible."""

import requests
import os

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# From the JSON, these are preview image URLs for page 1-3
# Book: 七年级数学上册
test_urls = [
    ("r1", "https://r1-ndr.ykt.cbern.com.cn/edu_product/esp/assets/3bb14797-dc29-416f-ae7c-b6cd2f6b12d8.t/zh-CN/1688378060411/transcode/image/1.jpg"),
    ("r2", "https://r2-ndr.ykt.cbern.com.cn/edu_product/esp/assets/3bb14797-dc29-416f-ae7c-b6cd2f6b12d8.t/zh-CN/1688378060411/transcode/image/1.jpg"),
    ("r3", "https://r3-ndr.ykt.cbern.com.cn/edu_product/esp/assets/3bb14797-dc29-416f-ae7c-b6cd2f6b12d8.t/zh-CN/1688378060411/transcode/image/1.jpg"),
]

out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "test_images")
os.makedirs(out_dir, exist_ok=True)

for label, url in test_urls:
    print(f"Testing {label}...", end=" ", flush=True)
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        ct = r.headers.get("content-type", "?")
        print(f"[{r.status_code}] {ct} size={len(r.content)} bytes")
        if r.status_code == 200 and len(r.content) > 5000:
            path = os.path.join(out_dir, f"page1_{label}.jpg")
            with open(path, "wb") as f:
                f.write(r.content)
            print(f"  -> Saved: {path}")
    except Exception as e:
        print(f"[ERR] {type(e).__name__}: {e}")

# Also test thumbnail
print("\nTesting thumbnail...", flush=True)
thumb_url = "https://r1-ndr.ykt.cbern.com.cn/edu_product/esp/assets/3bb14797-dc29-416f-ae7c-b6cd2f6b12d8.pkg/thumbnails/1.png"
try:
    r = requests.get(thumb_url, headers=HEADERS, timeout=30)
    ct = r.headers.get("content-type", "?")
    print(f"[{r.status_code}] {ct} size={len(r.content)} bytes")
    if r.status_code == 200 and len(r.content) > 1000:
        path = os.path.join(out_dir, "thumbnail.png")
        with open(path, "wb") as f:
            f.write(r.content)
        print(f"  -> Saved: {path}")
except Exception as e:
    print(f"[ERR] {type(e).__name__}: {e}")

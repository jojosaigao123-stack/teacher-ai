"""Explore available textbook download sources."""

import requests

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

# Try the dzkbxz.com site which claims direct PDF downloads
print("=== Testing dzkbxz.com ===")
try:
    r = requests.get("https://www.dzkbxz.com/", headers=headers, timeout=10)
    print(f"Status: {r.status_code}, Length: {len(r.content)}")
except Exception as e:
    print(f"Error: {e}")

# Try dzskb.com
print("\n=== Testing dzskb.com book pages ===")
book_pages = [
    "https://www.dzskb.com/rjabgzsxbx1.html",  # 人教A版高中数学必修第一册
    "https://www.dzskb.com/rjabgzsxbx2.html",  # 必修第二册
]
for url in book_pages:
    try:
        r = requests.get(url, headers=headers, timeout=10)
        print(f"[{r.status_code}] {url} -> {len(r.content)} bytes")
        # Look for PDF links
        import re
        pdf_links = re.findall(r'href=["\']([^"\']*\.pdf[^"\']*)', r.text)
        download_links = re.findall(r'href=["\']([^"\']*(?:download|pan|quark|baidu)[^"\']*)', r.text, re.I)
        if pdf_links:
            print(f"  PDF links found: {pdf_links[:3]}")
        if download_links:
            print(f"  Download links found: {download_links[:3]}")
    except Exception as e:
        print(f"[ERR] {url}: {e}")

# Try basic.smartedu.cn catalog API
print("\n=== Testing smartedu catalog ===")
catalog_urls = [
    "https://s-file-1.ykt.cbern.com.cn/zxx/ndrv2/national_lesson/resources/tch_material/version/data_version.json",
    "https://s-file-2.ykt.cbern.com.cn/zxx/ndrv2/national_lesson/resources/tch_material/version/data_version.json",
    "https://x-]ndr-school.ykt.cbern.com.cn/edu_product/65/document/",
]
for url in catalog_urls:
    try:
        r = requests.get(url, headers=headers, timeout=8)
        ct = r.headers.get("content-type", "?")
        print(f"[{r.status_code}] {ct} -> {url[:70]}")
        if r.status_code == 200 and len(r.text) < 3000:
            print(f"  Content: {r.text[:500]}")
    except Exception as e:
        print(f"[ERR] {url[:70]}: {type(e).__name__}")

# Try direct pep.com.cn
print("\n=== Testing jc.pep.com.cn ===")
try:
    r = requests.get("https://jc.pep.com.cn", headers=headers, timeout=10)
    print(f"Status: {r.status_code}")
    # Look for book IDs or catalog
    links = re.findall(r'href=["\']([^"\']*book[^"\']*)', r.text, re.I)
    if links:
        print(f"  Book links: {links[:5]}")
except Exception as e:
    print(f"Error: {e}")

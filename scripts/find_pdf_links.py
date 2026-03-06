"""Parse dzskb.com pages to find PDF download links."""

import re
import requests

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

# Get the math A version textbook page
url = "https://www.dzskb.com/rjabgzsxbx1.html"
r = requests.get(url, headers=headers, timeout=10)
content = r.text

# Find all links
all_links = re.findall(r'href=["\']([^"\']+)', content)
print(f"Total links: {len(all_links)}")

# Filter for download-related links
for link in all_links:
    link_lower = link.lower()
    if any(k in link_lower for k in ["pdf", "download", "pan", "quark", "baidu", "lanzou", "cloud", "oss", "cdn", "file"]):
        print(f"  {link}")

print("\n=== Checking for JS-based download logic ===")
# Look for script content
scripts = re.findall(r'<script[^>]*>(.*?)</script>', content, re.DOTALL)
for i, script in enumerate(scripts):
    if any(k in script.lower() for k in ["download", "pdf", "url", "href", "fetch"]):
        print(f"Script #{i} ({len(script)} chars):")
        print(script[:500])
        print("---")

print("\n=== Looking for popup/modal content ===")
# Look for data attributes or hidden content
data_attrs = re.findall(r'data-[a-z]+=["\']([^"\']+)', content)
for attr in data_attrs:
    if any(k in attr.lower() for k in ["http", "url", "pdf", "file"]):
        print(f"  data attr: {attr}")

# Look at the download button area
download_section = re.findall(r'(?:下载|download|免费)[^<]{0,200}', content, re.I)
for d in download_section[:5]:
    print(f"  download context: {d[:150]}")

print("\n=== Version list page ===")
r2 = requests.get("https://www.dzskb.com/version/rjb/rjab", headers=headers, timeout=10)
# Find book links
book_links = re.findall(r'href=["\']([^"\']*\.html)[^"\']*', r2.text)
book_links_unique = list(set([l for l in book_links if "gzsx" in l.lower() or "shuxue" in l.lower() or "rjab" in l.lower()]))
print(f"Math book pages: {len(book_links_unique)}")
for bl in sorted(book_links_unique)[:20]:
    print(f"  {bl}")

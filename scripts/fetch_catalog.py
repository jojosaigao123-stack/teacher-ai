"""Fetch the complete textbook catalog from Smart Education Platform."""

import json
import os
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}

CATALOG_URLS = [
    "https://s-file-2.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/part_100.json",
    "https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/part_101.json",
    "https://s-file-1.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/part_102.json",
    "https://s-file-2.ykt.cbern.com.cn/zxx/ndrs/resources/tch_material/part_103.json",
]

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
os.makedirs(OUTPUT_DIR, exist_ok=True)

all_books = []

for url in CATALOG_URLS:
    filename = url.split("/")[-1]
    print(f"Fetching {filename}...")
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                all_books.extend(data)
                print(f"  Got {len(data)} items")
            elif isinstance(data, dict):
                items = data.get("data", data.get("items", data.get("resources", [data])))
                if isinstance(items, list):
                    all_books.extend(items)
                    print(f"  Got {len(items)} items from dict")
                else:
                    all_books.append(data)
                    print(f"  Got single item dict, keys: {list(data.keys())[:10]}")
            # Save raw file
            with open(os.path.join(OUTPUT_DIR, filename), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        else:
            print(f"  [{r.status_code}] Failed")
    except Exception as e:
        print(f"  Error: {e}")

print(f"\nTotal items collected: {len(all_books)}")

if all_books:
    # Analyze structure
    sample = all_books[0]
    print(f"\nSample item keys: {list(sample.keys())[:15]}")
    print(f"Sample item (partial): {json.dumps(sample, ensure_ascii=False)[:500]}")

    # Try to find textbook metadata fields
    for key in ["title", "tag_list", "tag_paths", "custom_properties", "ti_items"]:
        if key in sample:
            val = sample[key]
            print(f"\n  {key}: {json.dumps(val, ensure_ascii=False)[:300]}")

# Save catalog
catalog_path = os.path.join(OUTPUT_DIR, "textbook_catalog.json")
with open(catalog_path, "w", encoding="utf-8") as f:
    json.dump(all_books, f, ensure_ascii=False, indent=2)
print(f"\nFull catalog saved to: {catalog_path}")

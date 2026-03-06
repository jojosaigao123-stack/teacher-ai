# -*- coding: utf-8 -*-
"""
Complete pipeline: Download textbook page images -> OCR -> LLM -> Neo4j.

Each textbook's JSON detail contains preview images (Slide1..SlideN) that are
publicly accessible high-res scans of each textbook page.

Pipeline:
  1. Download all page images for a textbook
  2. OCR each page to extract text
  3. Send text to LLM to extract knowledge points & relations
  4. Write to Neo4j knowledge graph
"""

import json
import os
import sys
import io
import time
import re
import logging
import requests
from pathlib import Path

if hasattr(sys.stdout, "buffer") and (not isinstance(sys.stdout, io.TextIOWrapper) or sys.stdout.encoding != "utf-8"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
IMAGES_DIR = DATA_DIR / "textbook_images"
OCR_DIR = DATA_DIR / "textbook_ocr"
KG_DIR = DATA_DIR / "textbook_kg"
DETAILS_DIR = DATA_DIR / "textbook_details"

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# Pages to skip (cover, copyright, editors etc.)
SKIP_FRONT_PAGES = 3


# ============ Step 1: Download images ============

def get_sorted_pages(detail: dict) -> list[tuple[int, str]]:
    """Extract and sort page URLs from detail JSON."""
    previews = detail.get("custom_properties", {}).get("preview", {})
    pages = []
    for key, url in previews.items():
        match = re.search(r"Slide(\d+)", key)
        if match:
            page_num = int(match.group(1))
            pages.append((page_num, url))
    pages.sort(key=lambda x: x[0])
    return pages


def download_images(pages: list[tuple[int, str]], book_dir: Path) -> list[Path]:
    """Download all page images for a book. Skips already-downloaded."""
    book_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []

    for page_num, url in pages:
        img_path = book_dir / f"page_{page_num:03d}.jpg"
        if img_path.exists() and img_path.stat().st_size > 5000:
            downloaded.append(img_path)
            continue

        for attempt in range(3):
            try:
                r = requests.get(url, headers=HEADERS, timeout=30)
                if r.status_code == 200 and len(r.content) > 5000:
                    img_path.write_bytes(r.content)
                    downloaded.append(img_path)
                    break
                else:
                    logger.warning("  Page %d: HTTP %d (attempt %d)", page_num, r.status_code, attempt + 1)
            except Exception as e:
                logger.warning("  Page %d: %s (attempt %d)", page_num, type(e).__name__, attempt + 1)
            time.sleep(1)
        time.sleep(0.2)

    return downloaded


# ============ Step 2: OCR ============

_ocr_engine = None

def get_ocr():
    global _ocr_engine
    if _ocr_engine is None:
        import easyocr
        _ocr_engine = easyocr.Reader(["ch_sim", "en"], gpu=False)
    return _ocr_engine


def ocr_image(img_path: str) -> str:
    """OCR a single image using PIL to avoid OpenCV's Chinese path issue."""
    import numpy as np
    from PIL import Image as PILImage

    img = PILImage.open(img_path)
    img_array = np.array(img)

    reader = get_ocr()
    results = reader.readtext(img_array)
    lines = []
    for (bbox, text, confidence) in results:
        if confidence > 0.3 and text.strip():
            lines.append(text)
    return "\n".join(lines)


def ocr_book(image_paths: list[Path], ocr_output_dir: Path) -> str:
    """OCR all pages, save per-page text and return combined text."""
    ocr_output_dir.mkdir(parents=True, exist_ok=True)
    full_text_parts = []
    total = len(image_paths)

    for i, img_path in enumerate(image_paths):
        page_name = img_path.stem
        txt_path = ocr_output_dir / f"{page_name}.txt"

        if txt_path.exists() and txt_path.stat().st_size > 0:
            text = txt_path.read_text(encoding="utf-8")
        else:
            logger.info("  OCR %d/%d: %s", i + 1, total, page_name)
            text = ocr_image(str(img_path))
            txt_path.write_text(text, encoding="utf-8")

        if text.strip():
            full_text_parts.append(f"=== {page_name} ===\n{text}")

    full_text = "\n\n".join(full_text_parts)
    combined_path = ocr_output_dir / "full_text.txt"
    combined_path.write_text(full_text, encoding="utf-8")
    return full_text


# ============ Step 3: LLM Knowledge Extraction ============

EXTRACTION_PROMPT = """你是一位高级教育知识工程师。请从以下教材内容中提取结构化知识图谱。

## 任务
1. 提取所有知识点（实体）
2. 提取知识点之间的关系
3. 为每个知识点评估课标要求层次

## 输出严格 JSON:
{{
  "knowledge_points": [
    {{
      "id": "kp_<简短英文标识符>",
      "name": "知识点名称（中文）",
      "description": "一句话描述（中文）",
      "subject": "{subject}",
      "grade": "{grade}",
      "textbook": "{textbook}",
      "difficulty": 3,
      "standard_level": "understand"
    }}
  ],
  "relations": [
    {{
      "source": "kp_xxx",
      "target": "kp_yyy",
      "type": "PREREQUISITE_OF | CONTAINS | RELATED_TO | NEXT_IN_SEQUENCE",
      "weight": 0.8
    }}
  ]
}}

## 关系类型
- PREREQUISITE_OF: source 是 target 的前置知识
- CONTAINS: source 包含 target（父子关系，如章包含节）
- RELATED_TO: 相关但无严格依赖
- NEXT_IN_SEQUENCE: source 在教材中排在 target 前面

## standard_level 取值
- "know": 了解层次
- "understand": 理解层次，能在情境中应用
- "master": 掌握层次，能灵活解决问题

## 注意
- 只提取数学/物理/化学/语文/英语等学科的正式知识点
- 不要提取编者寄语、出版信息等非知识内容
- id 用英文，name/description 用中文
- 每个 chunk 提取 5-20 个知识点为宜

## 教材内容:
{content}
"""

CHUNK_SIZE = 4000


def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE) -> list[str]:
    if len(text) <= chunk_size:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        if end >= len(text):
            chunks.append(text[start:])
            break
        for sep in ["\n\n", "\n", "。", ".", "；", "，"]:
            pos = text.rfind(sep, start, end)
            if pos > start:
                end = pos + len(sep)
                break
        chunks.append(text[start:end])
        start = end
    return chunks


def _extract_chunk_llm(client, chunk: str, subject: str, grade: str, textbook: str) -> dict:
    prompt = EXTRACTION_PROMPT.format(
        content=chunk[:6000], subject=subject, grade=grade, textbook=textbook
    )
    response = client.chat.completions.create(
        model=os.getenv("LLM_MODEL", "deepseek-chat"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


def extract_knowledge_from_text(text: str, subject: str, grade: str, textbook: str) -> dict:
    """Extract knowledge using LLM, return merged {knowledge_points, relations}."""
    api_key = os.getenv("LLM_API_KEY", "")
    base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
    if not api_key:
        raise ValueError("LLM_API_KEY not set")

    from openai import OpenAI
    client = OpenAI(api_key=api_key, base_url=base_url)

    chunks = _chunk_text(text)
    logger.info("  LLM: %d chunks to process", len(chunks))

    all_kps = {}
    all_rels = []

    for i, chunk in enumerate(chunks):
        if len(chunk.strip()) < 50:
            continue
        try:
            result = _extract_chunk_llm(client, chunk, subject, grade, textbook)
            kps = result.get("knowledge_points", [])
            rels = result.get("relations", [])
            for kp in kps:
                all_kps[kp["id"]] = kp
            all_rels.extend(rels)
            logger.info("  LLM chunk %d/%d: %d KPs, %d rels", i + 1, len(chunks), len(kps), len(rels))
        except Exception as e:
            logger.error("  LLM chunk %d/%d failed: %s", i + 1, len(chunks), e)
        time.sleep(0.5)

    valid_ids = set(all_kps.keys())
    deduped_rels = []
    seen = set()
    for rel in all_rels:
        if rel["source"] in valid_ids and rel["target"] in valid_ids:
            key = (rel["source"], rel["target"], rel["type"])
            if key not in seen:
                seen.add(key)
                deduped_rels.append(rel)

    return {"knowledge_points": list(all_kps.values()), "relations": deduped_rels}


# ============ Step 4: Write to Neo4j ============

def write_to_neo4j(knowledge: dict):
    """Write extracted knowledge to Neo4j."""
    from neo4j import GraphDatabase

    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "teacher_ai_2026")

    driver = GraphDatabase.driver(uri, auth=(user, password))
    kps = knowledge["knowledge_points"]
    rels = knowledge["relations"]

    with driver.session() as session:
        for kp in kps:
            session.run(
                """MERGE (k:KnowledgePoint {id: $id})
                   SET k.name = $name,
                       k.description = $description,
                       k.subject = $subject,
                       k.grade = $grade,
                       k.textbook = $textbook,
                       k.difficulty = $difficulty,
                       k.standard_level = $standard_level""",
                id=kp["id"],
                name=kp.get("name", ""),
                description=kp.get("description", ""),
                subject=kp.get("subject", ""),
                grade=kp.get("grade", ""),
                textbook=kp.get("textbook", ""),
                difficulty=kp.get("difficulty", 3),
                standard_level=kp.get("standard_level", "understand"),
            )

        ALLOWED = {"PREREQUISITE_OF", "CONTAINS", "RELATED_TO", "NEXT_IN_SEQUENCE"}
        for rel in rels:
            rel_type = rel["type"]
            if rel_type not in ALLOWED:
                continue
            session.run(
                f"""MATCH (a:KnowledgePoint {{id: $source}})
                    MATCH (b:KnowledgePoint {{id: $target}})
                    MERGE (a)-[r:{rel_type}]->(b)
                    SET r.weight = $weight""",
                source=rel["source"],
                target=rel["target"],
                weight=rel.get("weight", 0.5),
            )

    driver.close()
    logger.info("  Neo4j: %d nodes, %d relations written", len(kps), len(rels))


# ============ Main Pipeline ============

def detect_subject_grade(detail: dict) -> tuple[str, str, str]:
    """Extract subject, grade, textbook name from detail JSON."""
    tags = {t.get("tag_name", "") for t in detail.get("tag_list", [])}
    tag_str = " ".join(tags)

    subject = "unknown"
    for s in ["数学", "物理", "化学", "语文", "英语", "生物", "历史", "地理", "政治"]:
        if s in tag_str:
            subject = s
            break

    grade = "unknown"
    grade_keywords = [
        "七年级", "八年级", "九年级",
        "高一", "高二", "高三", "高中",
        "必修", "选择性必修", "选修",
    ]
    for g in grade_keywords:
        if g in tag_str:
            grade = g
            break

    title = detail.get("title", "") or ""
    if not title:
        for t in detail.get("tag_list", []):
            if "教材" not in t.get("tag_name", "") and "电子" not in t.get("tag_name", ""):
                title += t.get("tag_name", "") + " "

    return subject, grade, title.strip()


def process_one_book(detail_path: Path, max_pages: int = 0, skip_llm: bool = False):
    """Full pipeline for one textbook."""
    detail = json.loads(detail_path.read_text(encoding="utf-8"))

    title = detail_path.stem
    book_id = detail.get("id", "unknown")
    subject, grade, textbook_name = detect_subject_grade(detail)

    print(f"\n{'='*60}")
    print(f"  Book: {title}")
    print(f"  ID: {book_id}")
    print(f"  Subject: {subject}, Grade: {grade}")

    # Step 1: Get page URLs
    pages = get_sorted_pages(detail)
    total_pages = len(pages)

    # Skip cover/copyright pages
    content_pages = pages[SKIP_FRONT_PAGES:]
    if max_pages > 0:
        content_pages = content_pages[:max_pages]
    print(f"  Total pages: {total_pages}, content pages: {len(content_pages)} (skipped {SKIP_FRONT_PAGES} front)")

    # Step 2: Download images
    book_img_dir = IMAGES_DIR / book_id
    print(f"  Downloading images...", end=" ", flush=True)
    image_paths = download_images(content_pages, book_img_dir)
    print(f"{len(image_paths)} ready")

    # Step 3: OCR
    book_ocr_dir = OCR_DIR / book_id
    print(f"  Running OCR...")
    full_text = ocr_book(image_paths, book_ocr_dir)
    char_count = len(full_text)
    print(f"  OCR done: {char_count} chars")

    if char_count < 100:
        logger.warning("  Too little text extracted, skipping LLM")
        return {"text": full_text, "knowledge": None}

    # Step 4: LLM knowledge extraction
    kg_output = KG_DIR / f"{book_id}.json"
    kg_output.parent.mkdir(parents=True, exist_ok=True)

    if skip_llm:
        print("  LLM: skipped (--skip-llm)")
        return {"text": full_text, "knowledge": None}

    if kg_output.exists():
        knowledge = json.loads(kg_output.read_text(encoding="utf-8"))
        print(f"  LLM: loaded cached ({len(knowledge['knowledge_points'])} KPs)")
    else:
        try:
            knowledge = extract_knowledge_from_text(full_text, subject, grade, textbook_name)
            kg_output.write_text(json.dumps(knowledge, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"  LLM: extracted {len(knowledge['knowledge_points'])} KPs, {len(knowledge['relations'])} rels")
        except Exception as e:
            logger.error("  LLM extraction failed: %s", e)
            return {"text": full_text, "knowledge": None}

    # Step 5: Write to Neo4j
    try:
        write_to_neo4j(knowledge)
    except Exception as e:
        logger.error("  Neo4j write failed: %s", e)

    return {"text": full_text, "knowledge": knowledge}


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Textbook -> Knowledge Graph pipeline")
    parser.add_argument("--book", help="Match book filename (partial)")
    parser.add_argument("--max-pages", type=int, default=0, help="Max content pages per book (0=all)")
    parser.add_argument("--list", action="store_true", help="List available books")
    parser.add_argument("--skip-llm", action="store_true", help="Only download + OCR, skip LLM/Neo4j")
    parser.add_argument("--only-download", action="store_true", help="Only download images")
    args = parser.parse_args()

    detail_files = sorted(DETAILS_DIR.glob("*.json"))

    if args.list:
        print(f"Available textbooks ({len(detail_files)}):\n")
        for f in detail_files:
            d = json.loads(f.read_text(encoding="utf-8"))
            pages = len(d.get("custom_properties", {}).get("preview", {}))
            tags = [t.get("tag_name", "") for t in d.get("tag_list", [])]
            print(f"  [{pages}p] {f.stem}  ({', '.join(tags[:4])})")
        return

    if args.book:
        matches = [f for f in detail_files if args.book in f.name]
        if not matches:
            print(f"No book matching '{args.book}'")
            return
        detail_files = matches

    print(f"{'='*60}")
    print(f" Textbook Knowledge Graph Pipeline")
    print(f" Books: {len(detail_files)}")
    print(f" Images: {IMAGES_DIR}")
    print(f" OCR: {OCR_DIR}")
    print(f" KG: {KG_DIR}")
    print(f"{'='*60}")

    stats = {"success": 0, "failed": 0, "total_kps": 0, "total_rels": 0}

    for detail_path in detail_files:
        try:
            result = process_one_book(
                detail_path,
                max_pages=args.max_pages,
                skip_llm=args.skip_llm or args.only_download,
            )
            if result.get("knowledge"):
                kg = result["knowledge"]
                stats["total_kps"] += len(kg.get("knowledge_points", []))
                stats["total_rels"] += len(kg.get("relations", []))
            stats["success"] += 1
        except Exception as e:
            logger.error("Failed: %s — %s", detail_path.stem, e)
            stats["failed"] += 1

    print(f"\n{'='*60}")
    print(f" Pipeline Summary")
    print(f" Success: {stats['success']}, Failed: {stats['failed']}")
    print(f" Total KPs: {stats['total_kps']}, Total Rels: {stats['total_rels']}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()

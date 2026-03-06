# -*- coding: utf-8 -*-
"""
Demo: Full pipeline for ONE textbook (高中数学A版必修第一册).
Download images -> OCR -> Qwen LLM extract -> Neo4j write.

Only processes pages 4-15 (skip cover/copyright, focus on TOC + Chapter 1).
"""

import json
import os
import sys
import io
import time
import re
import logging
import requests
import numpy as np
from pathlib import Path
from PIL import Image as PILImage

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DETAILS_DIR = DATA_DIR / "textbook_details"

from dotenv import load_dotenv
load_dotenv(BASE_DIR / ".env")
QWEN_API_KEY = os.environ["QWEN_API_KEY"]
QWEN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
QWEN_MODEL = "qwen-plus"

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "teacher_ai_2026"

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# ================================================================
# Step 1: Find the book
# ================================================================

def find_book(keyword: str) -> Path:
    for f in DETAILS_DIR.glob("*.json"):
        if keyword in f.stem:
            return f
    raise FileNotFoundError(f"No book matching '{keyword}'")


# ================================================================
# Step 2: Download + OCR specific pages
# ================================================================

_ocr_reader = None

def get_ocr():
    global _ocr_reader
    if _ocr_reader is None:
        import easyocr
        _ocr_reader = easyocr.Reader(["ch_sim", "en"], gpu=False)
    return _ocr_reader


def download_and_ocr_page(page_num: int, url: str, cache_dir: Path) -> str:
    """Download one page image and OCR it. Returns extracted text."""
    cache_dir.mkdir(parents=True, exist_ok=True)

    txt_path = cache_dir / f"page_{page_num:03d}.txt"
    if txt_path.exists() and txt_path.stat().st_size > 0:
        return txt_path.read_text(encoding="utf-8")

    img_path = cache_dir / f"page_{page_num:03d}.jpg"

    if not (img_path.exists() and img_path.stat().st_size > 5000):
        logger.info("  Downloading page %d...", page_num)
        for attempt in range(3):
            try:
                r = requests.get(url, headers=HEADERS, timeout=30)
                if r.status_code == 200 and len(r.content) > 5000:
                    img_path.write_bytes(r.content)
                    break
                else:
                    logger.warning("  Page %d: HTTP %d (attempt %d)", page_num, r.status_code, attempt + 1)
            except Exception as e:
                logger.warning("  Page %d download error: %s (attempt %d)", page_num, type(e).__name__, attempt + 1)
                time.sleep(2)
        else:
            logger.error("  Page %d: all download attempts failed, skipping", page_num)
            return ""

    logger.info("  OCR page %d...", page_num)
    img = PILImage.open(str(img_path))
    img_array = np.array(img)

    reader = get_ocr()
    results = reader.readtext(img_array)
    lines = []
    for (bbox, text, confidence) in results:
        if confidence > 0.3 and text.strip():
            lines.append(text)

    text = "\n".join(lines)
    txt_path.write_text(text, encoding="utf-8")
    return text


# ================================================================
# Step 3: LLM knowledge extraction (Qwen)
# ================================================================

EXTRACTION_PROMPT = """你是一位高级教育知识工程师。请从以下教材内容中提取结构化知识图谱。

## 任务
1. 提取所有知识点（实体），包括概念、定义、定理、公式、方法等
2. 提取知识点之间的关系
3. 为每个知识点评估课标要求层次

## 输出严格 JSON（不要输出任何其他内容）:
{{
  "knowledge_points": [
    {{
      "id": "kp_<简短英文标识符>",
      "name": "知识点名称（中文）",
      "description": "一句话描述（中文）",
      "subject": "{subject}",
      "grade": "{grade}",
      "chapter": "所在章节",
      "difficulty": 3,
      "standard_level": "understand"
    }}
  ],
  "relations": [
    {{
      "source": "kp_xxx",
      "target": "kp_yyy",
      "type": "PREREQUISITE_OF",
      "weight": 0.8
    }}
  ]
}}

## 关系类型
- PREREQUISITE_OF: source 是 target 的前置知识
- CONTAINS: source 包含 target（如章包含节、大知识点包含小知识点）
- RELATED_TO: 相关但无严格依赖
- NEXT_IN_SEQUENCE: source 在教材中排在 target 前面

## standard_level 取值
- "know": 了解层次
- "understand": 理解层次
- "master": 掌握层次

## difficulty 取值: 1(最简单)-5(最难)

## 注意
- 只提取正式的学科知识点，不要提取编者寄语、出版信息
- 每个 chunk 提取 5-20 个知识点
- id 必须是唯一的英文标识符（如 kp_set_concept, kp_union_operation）
- name 和 description 必须用中文

## 教材内容:
{content}
"""


def llm_extract(text: str, subject: str, grade: str) -> dict:
    """Call Qwen to extract knowledge from text."""
    from openai import OpenAI
    client = OpenAI(api_key=QWEN_API_KEY, base_url=QWEN_BASE_URL)

    prompt = EXTRACTION_PROMPT.format(
        content=text[:8000], subject=subject, grade=grade
    )

    response = client.chat.completions.create(
        model=QWEN_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content
    return json.loads(raw)


# ================================================================
# Step 4: Write to Neo4j
# ================================================================

def write_neo4j(knowledge: dict):
    from neo4j import GraphDatabase
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    kps = knowledge.get("knowledge_points", [])
    rels = knowledge.get("relations", [])

    with driver.session() as session:
        for kp in kps:
            session.run(
                """MERGE (k:KnowledgePoint {id: $id})
                   SET k.name = $name,
                       k.description = $description,
                       k.subject = $subject,
                       k.grade = $grade,
                       k.chapter = $chapter,
                       k.textbook = $textbook,
                       k.unit = $unit,
                       k.difficulty = $difficulty,
                       k.standard_level = $standard_level""",
                id=kp["id"],
                name=kp.get("name", ""),
                description=kp.get("description", ""),
                subject=kp.get("subject", ""),
                grade=kp.get("grade", ""),
                chapter=kp.get("chapter", ""),
                textbook=kp.get("textbook", ""),
                unit=kp.get("unit", kp.get("chapter", "")),
                difficulty=kp.get("difficulty", 3),
                standard_level=kp.get("standard_level", "understand"),
            )

        ALLOWED = {"PREREQUISITE_OF", "CONTAINS", "RELATED_TO", "NEXT_IN_SEQUENCE"}
        for rel in rels:
            rel_type = rel.get("type", "RELATED_TO")
            if rel_type not in ALLOWED:
                rel_type = "RELATED_TO"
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
    return len(kps), len(rels)


# ================================================================
# Main
# ================================================================

def main():
    # Find 高中数学A版必修第一册
    book_path = find_book("数学_A版_必修 第一册")
    detail = json.loads(book_path.read_text(encoding="utf-8"))
    book_id = detail["id"]

    print(f"Book: {book_path.stem}")
    print(f"ID: {book_id}")

    # Get sorted page URLs
    previews = detail.get("custom_properties", {}).get("preview", {})
    pages = []
    for key, url in previews.items():
        m = re.search(r"Slide(\d+)", key)
        if m:
            pages.append((int(m.group(1)), url))
    pages.sort()

    # Process pages 4-15 (skip cover, get TOC + chapter 1 start)
    start_page, end_page = 4, 20
    target_pages = [(n, u) for n, u in pages if start_page <= n <= end_page]
    print(f"Processing pages {start_page}-{end_page} ({len(target_pages)} pages)")

    # Cache directory
    cache_dir = DATA_DIR / "demo_ocr" / book_id

    # Step 1+2: Download + OCR
    print("\n--- Step 1+2: Download & OCR ---")
    all_text_parts = []
    for page_num, url in target_pages:
        text = download_and_ocr_page(page_num, url, cache_dir)
        if text.strip():
            all_text_parts.append(f"[第{page_num}页]\n{text}")
        print(f"  Page {page_num}: {len(text)} chars")

    full_text = "\n\n".join(all_text_parts)
    print(f"\nTotal OCR text: {len(full_text)} chars")

    # Save OCR text
    ocr_file = cache_dir / "combined_text.txt"
    ocr_file.write_text(full_text, encoding="utf-8")
    print(f"Saved to: {ocr_file}")

    # Step 3: LLM extraction (chunk by ~4000 chars)
    print("\n--- Step 3: Qwen LLM Knowledge Extraction ---")
    chunk_size = 4000
    chunks = []
    if len(full_text) <= chunk_size:
        chunks = [full_text]
    else:
        start = 0
        while start < len(full_text):
            end = min(start + chunk_size, len(full_text))
            if end < len(full_text):
                for sep in ["\n\n", "\n", "。"]:
                    pos = full_text.rfind(sep, start, end)
                    if pos > start:
                        end = pos + len(sep)
                        break
            chunks.append(full_text[start:end])
            start = end

    print(f"Split into {len(chunks)} chunks")

    all_kps = {}
    all_rels = []

    for i, chunk in enumerate(chunks):
        if len(chunk.strip()) < 50:
            continue
        print(f"\n  Chunk {i+1}/{len(chunks)} ({len(chunk)} chars)...")
        try:
            result = llm_extract(chunk, subject="数学", grade="高一")
            kps = result.get("knowledge_points", [])
            rels = result.get("relations", [])
            for kp in kps:
                all_kps[kp["id"]] = kp
            all_rels.extend(rels)
            print(f"    -> {len(kps)} KPs, {len(rels)} relations")
            for kp in kps:
                print(f"       {kp['id']}: {kp['name']}")
        except Exception as e:
            print(f"    -> ERROR: {e}")
        time.sleep(1)

    # Deduplicate relations
    valid_ids = set(all_kps.keys())
    seen_rels = set()
    deduped_rels = []
    for rel in all_rels:
        if rel["source"] in valid_ids and rel["target"] in valid_ids:
            key = (rel["source"], rel["target"], rel.get("type", ""))
            if key not in seen_rels:
                seen_rels.add(key)
                deduped_rels.append(rel)

    knowledge = {
        "knowledge_points": list(all_kps.values()),
        "relations": deduped_rels,
    }

    # Save KG JSON
    kg_file = cache_dir / "knowledge_graph.json"
    kg_file.write_text(json.dumps(knowledge, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nKG saved: {kg_file}")
    print(f"Total: {len(all_kps)} knowledge points, {len(deduped_rels)} relations")

    # Step 4: Write to Neo4j
    print("\n--- Step 4: Write to Neo4j ---")
    try:
        n_nodes, n_rels = write_neo4j(knowledge)
        print(f"Written: {n_nodes} nodes, {n_rels} relations")
    except Exception as e:
        print(f"Neo4j write failed: {e}")

    # Summary
    print(f"\n{'='*60}")
    print(f" PIPELINE COMPLETE!")
    print(f" Book: {book_path.stem}")
    print(f" Pages: {start_page}-{end_page}")
    print(f" OCR chars: {len(full_text)}")
    print(f" Knowledge points: {len(all_kps)}")
    print(f" Relations: {len(deduped_rels)}")
    print(f" Files:")
    print(f"   OCR: {ocr_file}")
    print(f"   KG:  {kg_file}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()

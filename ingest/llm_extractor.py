"""LLM-based knowledge extraction from document text."""

import json
import logging
from dataclasses import dataclass, field
from openai import OpenAI

from .config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

logger = logging.getLogger(__name__)

EXTRACTION_PROMPT = """You are a senior education knowledge engineer.
Extract structured knowledge from the following educational content.

## Task
1. Extract all knowledge points (entities)
2. Extract relationships between knowledge points
3. For each knowledge point, assess a curriculum standard level

## Output strict JSON:
{
  "knowledge_points": [
    {
      "id": "kp_<short_snake_case_identifier>",
      "name": "Knowledge point name (Chinese)",
      "description": "One sentence description (Chinese)",
      "subject": "Subject name (e.g. math/physics/chemistry)",
      "difficulty": 3,
      "standard_level": "understand"
    }
  ],
  "relations": [
    {
      "source": "kp_xxx",
      "target": "kp_yyy",
      "type": "PREREQUISITE_OF | CONTAINS | RELATED_TO | NEXT_IN_SEQUENCE",
      "weight": 0.8
    }
  ]
}

## Relation types
- PREREQUISITE_OF: source is prerequisite knowledge for target
- CONTAINS: source contains target (parent-child)
- RELATED_TO: related but no strict dependency
- NEXT_IN_SEQUENCE: source comes before target in textbook order

## standard_level values
- "know": basic awareness level
- "understand": can apply in context
- "master": can flexibly solve problems

## Content:
{content}
"""

CHUNK_SIZE = 6000  # characters per chunk to avoid token limits


@dataclass
class ExtractionResult:
    knowledge_points: list[dict] = field(default_factory=list)
    relations: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _get_client() -> OpenAI:
    if not LLM_API_KEY:
        raise ValueError(
            "LLM_API_KEY not set. Set the LLM_API_KEY environment variable "
            "or update ingest/config.py"
        )
    return OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)


def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE) -> list[str]:
    """Split text into chunks, trying to break at paragraph boundaries."""
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        if end >= len(text):
            chunks.append(text[start:])
            break
        # find a good break point (paragraph or sentence boundary)
        for sep in ["\n\n", "\n", "。", ".", "；", ";", "，", ","]:
            pos = text.rfind(sep, start, end)
            if pos > start:
                end = pos + len(sep)
                break
        chunks.append(text[start:end])
        start = end
    return chunks


def _extract_chunk(client: OpenAI, chunk: str) -> dict:
    prompt = EXTRACTION_PROMPT.format(content=chunk[:8000])
    response = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


def _validate(data: dict) -> list[str]:
    errors = []
    kp_ids = {kp["id"] for kp in data.get("knowledge_points", [])}

    if not kp_ids:
        errors.append("No knowledge points extracted")

    for rel in data.get("relations", []):
        if rel["source"] not in kp_ids:
            errors.append(f"Relation references unknown source: {rel['source']}")
        if rel["target"] not in kp_ids:
            errors.append(f"Relation references unknown target: {rel['target']}")
        if rel["source"] == rel["target"]:
            errors.append(f"Self-loop detected: {rel['source']}")

    valid_levels = {"know", "understand", "master"}
    for kp in data.get("knowledge_points", []):
        if not 1 <= kp.get("difficulty", 0) <= 5:
            errors.append(f"Invalid difficulty for {kp['name']}: {kp.get('difficulty')}")
        if kp.get("standard_level") not in valid_levels:
            errors.append(f"Invalid standard_level for {kp['name']}: {kp.get('standard_level')}")

    return errors


def _merge_results(results: list[dict]) -> dict:
    """Merge extraction results from multiple chunks, deduplicating by ID."""
    seen_kps = {}
    all_relations = []

    for r in results:
        for kp in r.get("knowledge_points", []):
            seen_kps[kp["id"]] = kp
        all_relations.extend(r.get("relations", []))

    valid_ids = set(seen_kps.keys())
    deduped_relations = []
    seen_rels = set()
    for rel in all_relations:
        if rel["source"] in valid_ids and rel["target"] in valid_ids:
            key = (rel["source"], rel["target"], rel["type"])
            if key not in seen_rels:
                seen_rels.add(key)
                deduped_relations.append(rel)

    return {
        "knowledge_points": list(seen_kps.values()),
        "relations": deduped_relations,
    }


def extract_knowledge(text: str) -> ExtractionResult:
    """Main entry: extract knowledge points and relations from text."""
    client = _get_client()
    chunks = _chunk_text(text)
    logger.info("Split into %d chunks for LLM extraction", len(chunks))

    chunk_results = []
    for i, chunk in enumerate(chunks):
        try:
            result = _extract_chunk(client, chunk)
            chunk_results.append(result)
            logger.info("Chunk %d/%d: %d KPs, %d relations",
                        i + 1, len(chunks),
                        len(result.get("knowledge_points", [])),
                        len(result.get("relations", [])))
        except Exception as e:
            logger.error("Chunk %d/%d failed: %s", i + 1, len(chunks), e)

    if not chunk_results:
        return ExtractionResult(errors=["All chunks failed LLM extraction"])

    merged = _merge_results(chunk_results)
    validation_errors = _validate(merged)

    return ExtractionResult(
        knowledge_points=merged["knowledge_points"],
        relations=merged["relations"],
        errors=validation_errors,
    )

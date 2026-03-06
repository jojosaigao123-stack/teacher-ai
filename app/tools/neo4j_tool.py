# -*- coding: utf-8 -*-
"""Neo4j knowledge graph query tools."""

import json
import logging
from neo4j import GraphDatabase
from app.agents.config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD

logger = logging.getLogger(__name__)


def _get_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))


def query_topic_context(subject: str, keyword: str) -> dict:
    """Query Neo4j directly for structured params + knowledge context.

    Returns dict with:
      - params: {subject, grade, topic, textbook, unit, chapter}
      - kg_context: {knowledge_points, relations, prerequisites, ...}
      - kg_found: bool
    """
    driver = _get_driver()
    result = {
        "params": {"subject": subject, "topic": keyword, "grade": "", "textbook": "", "unit": "", "chapter": ""},
        "kg_context": {"knowledge_points": [], "relations": [], "prerequisites": [], "subtopics": []},
        "kg_found": False,
    }

    try:
        with driver.session() as session:
            kp_records = session.run(
                """MATCH (k:KnowledgePoint)
                   WHERE k.name CONTAINS $keyword
                     AND ($subject = '' OR k.subject CONTAINS $subject)
                   RETURN k.id AS id, k.name AS name, k.description AS description,
                          k.subject AS subject, k.grade AS grade, k.chapter AS chapter,
                          k.textbook AS textbook, k.unit AS unit,
                          k.difficulty AS difficulty, k.standard_level AS standard_level
                   LIMIT 20""",
                keyword=keyword, subject=subject,
            ).data()

            if kp_records:
                result["kg_found"] = True
                result["kg_context"]["knowledge_points"] = kp_records

                main = kp_records[0]
                result["params"]["subject"] = main.get("subject") or subject
                result["params"]["grade"] = main.get("grade", "")
                result["params"]["textbook"] = main.get("textbook", "")
                result["params"]["unit"] = main.get("unit", "")
                result["params"]["chapter"] = main.get("chapter", "")

                kp_ids = [kp["id"] for kp in kp_records]

                rel_records = session.run(
                    """MATCH (a:KnowledgePoint)-[r]->(b:KnowledgePoint)
                       WHERE a.id IN $ids OR b.id IN $ids
                       RETURN a.name AS source_name, a.id AS source_id,
                              type(r) AS relation_type, r.weight AS weight,
                              b.name AS target_name, b.id AS target_id
                       LIMIT 50""",
                    ids=kp_ids,
                ).data()
                result["kg_context"]["relations"] = rel_records

                for rel in rel_records:
                    if rel["relation_type"] == "PREREQUISITE_OF" and rel["target_id"] in kp_ids:
                        result["kg_context"]["prerequisites"].append(rel["source_name"])
                    if rel["relation_type"] == "CONTAINS" and rel["source_id"] in kp_ids:
                        result["kg_context"]["subtopics"].append(rel["target_name"])

    except Exception as e:
        logger.error("Neo4j query failed: %s", e)
        result["error"] = str(e)
    finally:
        driver.close()

    return result

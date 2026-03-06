"""Write extracted knowledge to Neo4j and PostgreSQL."""

import logging
from contextlib import contextmanager

import psycopg2
from neo4j import GraphDatabase

from .config import PG_DSN, NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD

logger = logging.getLogger(__name__)


@contextmanager
def get_pg_conn():
    conn = psycopg2.connect(PG_DSN)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def get_neo4j_session():
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    try:
        with driver.session() as session:
            yield session
    finally:
        driver.close()


def record_ingestion(filename: str, file_type: str, file_size: int) -> int:
    """Create an ingestion record, return its ID."""
    with get_pg_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO document_ingestions (filename, file_type, file_size, status)
               VALUES (%s, %s, %s, 'processing') RETURNING id""",
            (filename, file_type, file_size),
        )
        row_id = cur.fetchone()[0]
        cur.close()
        return row_id


def update_ingestion(ingestion_id: int, *, status: str,
                     knowledge_count: int = 0,
                     extracted_text: str = None,
                     error_message: str = None):
    with get_pg_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """UPDATE document_ingestions
               SET status = %s, knowledge_count = %s,
                   extracted_text = %s, error_message = %s,
                   completed_at = NOW()
               WHERE id = %s""",
            (status, knowledge_count, extracted_text, error_message, ingestion_id),
        )
        cur.close()


def write_knowledge_to_neo4j(knowledge_points: list[dict], relations: list[dict]) -> dict:
    """Write knowledge points and relations to Neo4j. Returns stats."""
    stats = {"nodes_created": 0, "nodes_merged": 0, "relations_created": 0}

    with get_neo4j_session() as session:
        for kp in knowledge_points:
            result = session.run(
                """MERGE (k:KnowledgePoint {id: $id})
                   ON CREATE SET k.name = $name,
                                 k.description = $description,
                                 k.subject = $subject,
                                 k.difficulty = $difficulty,
                                 k.standard_level = $standard_level
                   ON MATCH SET  k.name = $name,
                                 k.description = $description,
                                 k.subject = $subject,
                                 k.difficulty = $difficulty,
                                 k.standard_level = $standard_level
                   RETURN k.id AS id""",
                id=kp["id"],
                name=kp.get("name", ""),
                description=kp.get("description", ""),
                subject=kp.get("subject", ""),
                difficulty=kp.get("difficulty", 3),
                standard_level=kp.get("standard_level", "understand"),
            )
            record = result.single()
            if record:
                stats["nodes_merged"] += 1
            logger.debug("Merged KP: %s", kp["id"])

        ALLOWED_REL_TYPES = {"PREREQUISITE_OF", "CONTAINS", "RELATED_TO", "NEXT_IN_SEQUENCE"}

        for rel in relations:
            rel_type = rel["type"]
            if rel_type not in ALLOWED_REL_TYPES:
                logger.warning("Skipping unknown relation type: %s", rel_type)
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
            stats["relations_created"] += 1
            logger.debug("Created relation: %s -[%s]-> %s",
                         rel["source"], rel_type, rel["target"])

    return stats


def get_graph_stats() -> dict:
    """Get current knowledge graph statistics."""
    with get_neo4j_session() as session:
        node_count = session.run(
            "MATCH (k:KnowledgePoint) RETURN count(k) AS cnt"
        ).single()["cnt"]

        rel_count = session.run(
            "MATCH ()-[r]->() RETURN count(r) AS cnt"
        ).single()["cnt"]

        subjects = session.run(
            "MATCH (k:KnowledgePoint) RETURN DISTINCT k.subject AS subject"
        ).data()

    return {
        "total_knowledge_points": node_count,
        "total_relations": rel_count,
        "subjects": [s["subject"] for s in subjects if s["subject"]],
    }

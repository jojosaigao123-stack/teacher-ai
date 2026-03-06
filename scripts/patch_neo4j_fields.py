# -*- coding: utf-8 -*-
"""One-time patch: add textbook and unit fields to existing KnowledgePoint nodes."""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from neo4j import GraphDatabase

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASSWORD = "teacher_ai_2026"

driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

with driver.session() as session:
    result = session.run(
        """MATCH (k:KnowledgePoint)
           WHERE k.subject = '数学' AND k.grade = '高一'
           SET k.textbook = '人教A版必修第一册',
               k.unit = COALESCE(k.chapter, '')
           RETURN count(k) AS updated"""
    ).single()
    print(f"Updated {result['updated']} nodes with textbook and unit fields")

    sample = session.run(
        """MATCH (k:KnowledgePoint)
           RETURN k.name AS name, k.subject AS subject, k.grade AS grade,
                  k.textbook AS textbook, k.unit AS unit, k.chapter AS chapter
           LIMIT 5"""
    ).data()
    for s in sample:
        print(f"  {s['name']} | subject={s['subject']} grade={s['grade']} textbook={s['textbook']} unit={s['unit']}")

driver.close()
print("Done!")

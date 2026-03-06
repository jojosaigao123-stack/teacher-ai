# -*- coding: utf-8 -*-
from neo4j import GraphDatabase
d = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "teacher_ai_2026"))
s = d.session()
r = s.run("MATCH (k:KnowledgePoint) RETURN count(k) AS cnt").single()
print(f"Neo4j OK: {r['cnt']} nodes")
sample = s.run("MATCH (k:KnowledgePoint) RETURN k.name AS n, k.textbook AS t LIMIT 3").data()
for x in sample:
    print(f"  {x['n']} | textbook={x['t']}")
d.close()

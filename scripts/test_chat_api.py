# -*- coding: utf-8 -*-
"""Quick test of the /api/chat endpoint."""
import sys, io, json, requests
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

resp = requests.post(
    "http://localhost:8080/api/chat",
    json={"message": "帮我做一个高中数学集合的交互式教学动画"},
    timeout=300,
)
data = resp.json()
print(f"Status: {resp.status_code}")
print(f"Intent: {data.get('intent')}")
print(f"Params: {json.dumps(data.get('params', {}), ensure_ascii=False)}")
print(f"Total time: {data.get('total_time_ms')}ms")
print(f"Error: {data.get('error', 'none')}")
print(f"HTML length: {len(data.get('html_code', ''))}")
print(f"Steps: {len(data.get('steps_log', []))}")
for s in data.get("steps_log", []):
    print(f"  [{s['step']}] {s['duration_ms']}ms")

if data.get("html_code"):
    with open("d:/ai-project/teacher-ai/data/test_animation.html", "w", encoding="utf-8") as f:
        f.write(data["html_code"])
    print("Saved to data/test_animation.html")

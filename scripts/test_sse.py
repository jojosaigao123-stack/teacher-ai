# -*- coding: utf-8 -*-
"""Test SSE streaming endpoint."""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import requests

resp = requests.post(
    "http://localhost:8080/api/chat/stream",
    json={"message": "生成集合的动画"},
    stream=True,
    timeout=300,
)
print(f"Status: {resp.status_code}")
print(f"Content-Type: {resp.headers.get('content-type')}")
print("--- Events ---")

count = 0
for line in resp.iter_lines(decode_unicode=True):
    if line:
        print(line[:200])
        count += 1
    if count > 30:
        print("... (truncated)")
        break

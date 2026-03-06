# -*- coding: utf-8 -*-
"""End-to-end test for Pipeline V2: SSE streaming with image generation."""
import sys, io, json, time
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import requests

API = "http://localhost:8080/api/chat/stream"
MESSAGE = "帮我做一个高中数学集合的概念的教学动画"

print(f"=== Pipeline V2 E2E Test ===")
print(f"Message: {MESSAGE}")
print()

start = time.time()
resp = requests.post(
    API,
    json={"message": MESSAGE},
    stream=True,
    timeout=600,
)

if resp.status_code != 200:
    print(f"ERROR: HTTP {resp.status_code}")
    sys.exit(1)

events = []
current_event = ""
for line in resp.iter_lines(decode_unicode=True):
    if line is None:
        continue
    if line.startswith("event: "):
        current_event = line[7:].strip()
    elif line.startswith("data: ") and current_event:
        try:
            data = json.loads(line[6:])
            events.append((current_event, data))

            if current_event == "pipeline_start":
                print(f"[START] {data.get('total_steps')} steps, session={data.get('session_id')}")
            elif current_event == "step_start":
                print(f"  [{data.get('step')}] {data.get('icon','')} {data.get('name')}: {data.get('desc')}...")
            elif current_event == "thinking":
                print(f"    💭 {data.get('content', '')[:80]}")
            elif current_event == "parallel_start":
                print(f"  ⚡ PARALLEL: {data.get('message')}")
            elif current_event == "image_gen_progress":
                print(f"    🎨 Images: {data.get('done')}/{data.get('total')}")
                for r in data.get("results", []):
                    status = "✅" if r.get("success") else "❌"
                    print(f"      Step {r.get('step')}: {status} {(r.get('url') or 'N/A')[:80]}")
            elif current_event == "step_done":
                dur = data.get("duration_ms", 0)
                out = data.get("output", "")[:80]
                print(f"    ✅ Done ({dur}ms): {out}")
            elif current_event == "step_error":
                print(f"    ❌ Error: {data.get('error', '')[:100]}")
                if data.get("fatal"):
                    print(f"    FATAL - pipeline will stop")
            elif current_event == "pipeline_done":
                total_ms = data.get("total_time_ms", 0)
                has_html = bool(data.get("html_code"))
                img_count = data.get("image_count", 0)
                err = data.get("error", "")
                print(f"\n[DONE] Total: {total_ms}ms, HTML: {has_html}, Images: {img_count}")
                if err:
                    print(f"  ERROR: {err}")
                if has_html:
                    html = data["html_code"]
                    print(f"  HTML length: {len(html)} chars")
                    has_img_tag = "loadImage" in html or "<img" in html
                    has_placeholder = "{{IMAGE_STEP_" in html
                    print(f"  Has image loading: {has_img_tag}")
                    print(f"  Remaining placeholders: {has_placeholder}")
        except json.JSONDecodeError:
            pass
        current_event = ""

elapsed = time.time() - start
print(f"\nTotal wall time: {elapsed:.1f}s")
print(f"Total events received: {len(events)}")

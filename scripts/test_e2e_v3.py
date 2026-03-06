# -*- coding: utf-8 -*-
"""End-to-end test for Pipeline V3 (JSON DSL architecture)."""

import io
import json
import os
import sys
import time

os.environ["PYTHONIOENCODING"] = "utf-8"
if not isinstance(sys.stdout, io.TextIOWrapper):
    pass
else:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

import requests

API_BASE = "http://localhost:8080"


def test_pipeline():
    print("=" * 60)
    print("Pipeline V3 E2E Test — JSON DSL Architecture")
    print("=" * 60)

    payload = {"message": "帮我做一个高中数学集合的交集的教学动画", "user_id": "test"}

    print(f"\n[请求] POST {API_BASE}/api/chat/stream")
    print(f"[消息] {payload['message']}")
    print("-" * 60)

    try:
        resp = requests.post(
            f"{API_BASE}/api/chat/stream",
            json=payload,
            stream=True,
            timeout=300,
        )
        resp.raise_for_status()
    except Exception as e:
        print(f"[错误] 连接失败: {e}")
        sys.exit(1)

    events = []
    current_event = ""
    html_code = ""
    total_time = 0

    for line in resp.iter_lines(decode_unicode=True):
        if not line:
            continue
        if line.startswith("event: "):
            current_event = line[7:].strip()
        elif line.startswith("data: ") and current_event:
            try:
                data = json.loads(line[6:])
                events.append({"event": current_event, "data": data})

                if current_event == "pipeline_start":
                    print(f"\n[Pipeline] 启动，共 {data.get('total_steps', '?')} 步")
                    for s in data.get("steps", []):
                        print(f"  {s.get('icon', '')} {s.get('name', s.get('id', ''))}: {s.get('desc', '')}")

                elif current_event == "step_start":
                    print(f"\n[{data.get('step', '')}] 开始 — {data.get('desc', '')}")

                elif current_event == "thinking":
                    print(f"  💭 {data.get('content', '')[:100]}")

                elif current_event == "step_done":
                    dur = data.get("duration_ms", 0)
                    output = data.get("output", "")
                    if isinstance(output, str):
                        output = output[:120]
                    print(f"  ✅ 完成 ({dur}ms): {output}")

                elif current_event == "step_error":
                    print(f"  ❌ 错误: {data.get('error', '')[:200]}")
                    if data.get("fatal"):
                        print("  [致命错误] Pipeline 终止")

                elif current_event == "parallel_start":
                    print(f"\n[并行] {data.get('message', '')}")

                elif current_event == "image_gen_progress":
                    print(f"  🖼️ 图片进度: {data.get('done', 0)}/{data.get('total', 0)}")

                elif current_event == "pipeline_done":
                    html_code = data.get("html_code", "")
                    total_time = data.get("total_time_ms", 0)
                    error = data.get("error", "")
                    img_count = data.get("image_count", 0)

                    print(f"\n{'=' * 60}")
                    if error:
                        print(f"[Pipeline 失败] {error}")
                    else:
                        print(f"[Pipeline 完成]")
                        print(f"  总耗时: {total_time / 1000:.1f}s")
                        print(f"  HTML 长度: {len(html_code)} 字符")
                        print(f"  图片数量: {img_count}")

                        if "scene-data" in html_code:
                            print(f"  ✅ HTML 包含 scene-data (JSON DSL)")
                        else:
                            print(f"  ⚠️ HTML 不包含 scene-data")

                        if "AnimationRenderer" in html_code:
                            print(f"  ✅ HTML 包含固定渲染引擎")
                        else:
                            print(f"  ⚠️ HTML 不包含固定渲染引擎")

            except json.JSONDecodeError:
                pass
            current_event = ""

    print(f"\n总共收到 {len(events)} 个 SSE 事件")

    if html_code:
        out_path = "data/test_output_v3.html"
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html_code)
        print(f"HTML 已保存到 {out_path}")

    print("=" * 60)
    return bool(html_code)


if __name__ == "__main__":
    success = test_pipeline()
    sys.exit(0 if success else 1)

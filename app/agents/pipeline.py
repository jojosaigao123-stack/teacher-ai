# -*- coding: utf-8 -*-
"""
Animation generation pipeline V3 — JSON DSL architecture.

LLM outputs structured JSON scene descriptions, NOT code.
A fixed, tested renderer engine executes the animations.

Flow: Router -> Neo4jQuery -> Planner -> parallel(ImageGen, SceneAgent) -> Assemble -> Validate -> HTML Template
"""

import asyncio
import json
import logging
import time
import traceback
import uuid
from typing import AsyncGenerator

from agents import Runner

from app.agents.router import router_agent
from app.agents.planner import planner_agent
from app.agents.scene import scene_agent
from app.tools.neo4j_tool import query_topic_context
from app.tools.image_gen import generate_images_parallel
from app.tools.scene_validator import parse_scene_json, validate_scene, build_retry_prompt
from app.tools.html_template import build_html

logger = logging.getLogger(__name__)

MAX_SCENE_RETRIES = 2

STEP_DESCRIPTIONS = {
    "router": {"name": "RouterAgent", "desc": "分析用户意图", "icon": "🔀"},
    "neo4j_query": {"name": "Neo4jQuery", "desc": "知识图谱直查", "icon": "🔍"},
    "planner": {"name": "PlannerAgent", "desc": "设计动画分镜", "icon": "📐"},
    "image_gen": {"name": "ImageGen", "desc": "生成教学图片", "icon": "🎨"},
    "scene_gen": {"name": "SceneAgent", "desc": "生成场景JSON", "icon": "🎭"},
    "validator": {"name": "Validator", "desc": "Schema校验修复", "icon": "✅"},
}


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _safe_parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {}


def _assemble_images(scene_data: dict, image_results: list[dict]) -> dict:
    """Replace {{IMAGE_STEP_N}} placeholders in assets with actual URLs."""
    assets = scene_data.get("assets", {})
    step_url_map: dict[int, str] = {}
    for img in image_results:
        step = img.get("step", 0)
        url = img.get("serve_path") or img.get("url") or ""
        if url:
            step_url_map[step] = url

    new_assets = {}
    for key, val in assets.items():
        if isinstance(val, str) and val.startswith("{{IMAGE_STEP_"):
            try:
                step_num = int(val.replace("{{IMAGE_STEP_", "").replace("}}", ""))
                new_assets[key] = step_url_map.get(step_num, "")
            except ValueError:
                new_assets[key] = val
        else:
            new_assets[key] = val

    scene_data["assets"] = new_assets
    return scene_data


async def run_animation_pipeline_stream(user_message: str) -> AsyncGenerator[str, None]:
    """Run pipeline V3 as async generator, yielding SSE events."""
    pipeline_start = time.time()
    session_id = uuid.uuid4().hex[:12]
    state = {
        "intent": "",
        "subject": "",
        "topic": "",
        "params": {},
        "kg_context": {},
        "lesson_plan": "",
        "plan_data": {},
        "scene_data": {},
        "image_results": [],
        "html_code": "",
        "error": "",
    }

    yield _sse("pipeline_start", {
        "message": user_message,
        "session_id": session_id,
        "total_steps": 6,
        "steps": [{"id": k, **v} for k, v in STEP_DESCRIPTIONS.items()],
    })

    # ==================== Step 1: Router ====================
    step = "router"
    t0 = time.time()
    yield _sse("step_start", {"step": step, **STEP_DESCRIPTIONS[step]})
    yield _sse("thinking", {"step": step, "content": f"正在分析用户意图：「{user_message}」"})

    try:
        route_result = await Runner.run(router_agent, input=user_message)
        route_output = route_result.final_output
        route_data = _safe_parse_json(route_output)
        state["intent"] = route_data.get("intent", "animation")
        state["subject"] = route_data.get("subject", "")
        state["topic"] = route_data.get("topic", user_message)
        dur = int((time.time() - t0) * 1000)
        yield _sse("step_done", {
            "step": step, "duration_ms": dur,
            "output": route_output,
            "parsed": route_data,
        })
    except Exception as e:
        logger.error("Router failed: %s", e)
        state["intent"] = "animation"
        state["topic"] = user_message
        dur = int((time.time() - t0) * 1000)
        yield _sse("step_error", {
            "step": step, "duration_ms": dur,
            "error": str(e), "fallback": "animation",
            "traceback": traceback.format_exc(),
        })

    if state["intent"] != "animation":
        yield _sse("pipeline_done", {
            "intent": state["intent"],
            "message": f"意图为 {state['intent']}，非动画请求",
            "total_time_ms": int((time.time() - pipeline_start) * 1000),
        })
        return

    # ==================== Step 2: Neo4j Direct Query ====================
    step = "neo4j_query"
    t0 = time.time()
    yield _sse("step_start", {"step": step, **STEP_DESCRIPTIONS[step]})

    subject = state["subject"] or ""
    topic = state["topic"] or user_message
    yield _sse("thinking", {"step": step, "content": f"正在 Neo4j 中直查「{subject} - {topic}」..."})

    try:
        kg_result = await asyncio.to_thread(query_topic_context, subject, topic)
        state["kg_context"] = kg_result
        state["params"] = kg_result.get("params", {})

        kp_count = len(kg_result.get("kg_context", {}).get("knowledge_points", []))
        rel_count = len(kg_result.get("kg_context", {}).get("relations", []))
        kg_found = kg_result.get("kg_found", False)
        params = state["params"]

        if kg_found:
            output_text = (
                f"命中知识图谱！找到 {kp_count} 个知识点，{rel_count} 条关系\n"
                f"学科：{params.get('subject', '')}  年级：{params.get('grade', '')}\n"
                f"教材：{params.get('textbook', '')}  单元：{params.get('unit', '')}"
            )
        else:
            output_text = "未在知识图谱中找到匹配，将使用大模型知识兜底"

        dur = int((time.time() - t0) * 1000)
        yield _sse("step_done", {
            "step": step, "duration_ms": dur,
            "output": output_text,
            "kg_found": kg_found,
            "params": params,
            "kp_count": kp_count,
            "rel_count": rel_count,
        })
    except Exception as e:
        logger.error("Neo4j query failed: %s", e)
        state["kg_context"] = {"kg_found": False, "params": {"subject": subject, "topic": topic}, "kg_context": {}}
        state["params"] = {"subject": subject, "topic": topic}
        dur = int((time.time() - t0) * 1000)
        yield _sse("step_error", {
            "step": step, "duration_ms": dur,
            "error": str(e),
            "traceback": traceback.format_exc(),
        })

    # ==================== Step 3: Planner ====================
    step = "planner"
    t0 = time.time()
    yield _sse("step_start", {"step": step, **STEP_DESCRIPTIONS[step]})
    yield _sse("thinking", {"step": step, "content": f"正在为「{topic}」设计教学动画分镜方案..."})

    kg_context_str = json.dumps(state["kg_context"], ensure_ascii=False, indent=2)
    plan_input = (
        f"## 参数\n{json.dumps(state['params'], ensure_ascii=False, indent=2)}\n\n"
        f"## 知识图谱上下文\n{kg_context_str}\n\n"
        f"请设计一个教学动画分镜方案，每步必须包含 image_prompt（英文）和 animation_type。"
    )
    try:
        plan_result = await Runner.run(planner_agent, input=plan_input)
        state["lesson_plan"] = plan_result.final_output
        state["plan_data"] = _safe_parse_json(plan_result.final_output)
        dur = int((time.time() - t0) * 1000)
        plan_preview = state["lesson_plan"][:800] if len(state["lesson_plan"]) > 800 else state["lesson_plan"]
        yield _sse("step_done", {
            "step": step, "duration_ms": dur,
            "output": plan_preview,
            "step_count": len(state["plan_data"].get("steps", [])),
        })
    except Exception as e:
        logger.error("Planner failed: %s", e)
        state["error"] = f"Planner failed: {e}"
        dur = int((time.time() - t0) * 1000)
        yield _sse("step_error", {"step": step, "duration_ms": dur, "error": str(e), "fatal": True, "traceback": traceback.format_exc()})
        yield _sse("pipeline_done", {
            "error": state["error"],
            "total_time_ms": int((time.time() - pipeline_start) * 1000),
        })
        return

    # ==================== Step 4+5: Parallel ImageGen + SceneAgent ====================
    yield _sse("parallel_start", {
        "steps": ["image_gen", "scene_gen"],
        "message": "图片生成和场景JSON生成并行执行中...",
    })

    plan_steps = state["plan_data"].get("steps", [])
    image_style = state["plan_data"].get("image_style", "flat_vector")
    style_suffix_map = {
        "flat_vector": ", flat vector illustration style, clean white background, no text",
        "cartoon": ", colorful cartoon style, clean background, no text, child-friendly",
        "realistic": ", realistic digital illustration, clean background, no text, educational",
    }
    style_suffix = style_suffix_map.get(image_style, style_suffix_map["flat_vector"])

    image_prompts = []
    for s in plan_steps:
        prompt = s.get("image_prompt", s.get("visual_description", ""))
        if prompt and not prompt.endswith(style_suffix):
            prompt += style_suffix
        image_prompts.append({"step": s.get("step", len(image_prompts) + 1), "prompt": prompt})

    event_queue: asyncio.Queue = asyncio.Queue()
    SENTINEL = ("__DONE__", {})

    async def do_image_gen():
        t_img = time.time()
        await event_queue.put(("step_start", {"step": "image_gen", **STEP_DESCRIPTIONS["image_gen"]}))
        await event_queue.put(("thinking", {"step": "image_gen", "content": f"正在并发生成 {len(image_prompts)} 张教学图片..."}))

        results = await generate_images_parallel(image_prompts, session_id)

        success_count = sum(1 for r in results if r.get("success"))
        dur_img = int((time.time() - t_img) * 1000)
        await event_queue.put(("image_gen_progress", {
            "step": "image_gen",
            "total": len(image_prompts),
            "done": success_count,
            "results": [{"step": r["step"], "success": r["success"], "url": r.get("serve_path") or r.get("url")} for r in results],
        }))
        await event_queue.put(("step_done", {
            "step": "image_gen", "duration_ms": dur_img,
            "output": f"成功生成 {success_count}/{len(image_prompts)} 张图片",
            "success_count": success_count,
        }))
        return results

    async def do_scene_gen():
        t_scene = time.time()
        await event_queue.put(("step_start", {"step": "scene_gen", **STEP_DESCRIPTIONS["scene_gen"]}))
        await event_queue.put(("thinking", {"step": "scene_gen", "content": "正在根据分镜方案生成结构化场景 JSON..."}))

        num_steps = len(plan_steps)
        image_refs = ", ".join(f"img_{i+1}: {{{{IMAGE_STEP_{s.get('step', i+1)}}}}}" for i, s in enumerate(plan_steps))

        scene_input = (
            f"## 动画分镜方案\n{state['lesson_plan']}\n\n"
            f"## 知识图谱上下文\n{json.dumps(state['kg_context'], ensure_ascii=False, indent=2)}\n\n"
            f"共有 {num_steps} 个步骤。assets 中请使用以下图片占位符：\n{image_refs}\n\n"
            f"请根据以上分镜方案，输出完整的 JSON 场景描述。"
        )

        scene_result = await Runner.run(scene_agent, input=scene_input)
        raw_output = scene_result.final_output

        dur_scene = int((time.time() - t_scene) * 1000)
        await event_queue.put(("step_done", {
            "step": "scene_gen", "duration_ms": dur_scene,
            "output": f"场景 JSON 生成完成 ({len(raw_output)} 字符)",
        }))
        return raw_output

    async def run_parallel():
        try:
            img_results, scene_raw = await asyncio.gather(
                do_image_gen(), do_scene_gen()
            )
            state["image_results"] = img_results
            state["scene_raw"] = scene_raw
        except Exception as e:
            logger.error("Parallel step failed: %s\n%s", e, traceback.format_exc())
            state["error"] = f"Parallel step failed: {e}"
            await event_queue.put(("step_error", {
                "step": "parallel",
                "error": str(e),
                "fatal": True,
                "traceback": traceback.format_exc(),
            }))
        finally:
            await event_queue.put(SENTINEL)

    parallel_task = asyncio.create_task(run_parallel())

    while True:
        evt, data = await event_queue.get()
        if evt == "__DONE__":
            break
        yield _sse(evt, data)

    await parallel_task

    if state["error"]:
        yield _sse("pipeline_done", {
            "error": state["error"],
            "total_time_ms": int((time.time() - pipeline_start) * 1000),
        })
        return

    # ==================== Step 6: Validate + Assemble + Build HTML ====================
    step = "validator"
    t0 = time.time()
    yield _sse("step_start", {"step": step, **STEP_DESCRIPTIONS[step]})

    scene_raw = state.get("scene_raw", "")
    scene_data, parse_error = parse_scene_json(scene_raw)

    if scene_data is None:
        yield _sse("thinking", {"step": step, "content": f"JSON 解析失败: {parse_error}，尝试重试..."})

        for retry in range(MAX_SCENE_RETRIES):
            retry_prompt = build_retry_prompt(
                state["lesson_plan"],
                None,
                [parse_error],
            )
            try:
                retry_result = await Runner.run(scene_agent, input=retry_prompt)
                scene_data, parse_error = parse_scene_json(retry_result.final_output)
                if scene_data is not None:
                    yield _sse("thinking", {"step": step, "content": f"重试 {retry + 1} 成功"})
                    break
            except Exception as e:
                logger.error("Scene retry %d failed: %s", retry + 1, e)

    if scene_data is None:
        state["error"] = f"场景 JSON 解析失败: {parse_error}"
        dur = int((time.time() - t0) * 1000)
        yield _sse("step_error", {"step": step, "duration_ms": dur, "error": state["error"], "fatal": True})
        yield _sse("pipeline_done", {
            "error": state["error"],
            "total_time_ms": int((time.time() - pipeline_start) * 1000),
        })
        return

    is_valid, issues, fixed_data = validate_scene(scene_data)
    if issues:
        yield _sse("thinking", {"step": step, "content": f"发现 {len(issues)} 个问题，自动修复中: {', '.join(issues[:3])}"})

    if not is_valid:
        yield _sse("thinking", {"step": step, "content": "存在严重问题，尝试让 SceneAgent 重新生成..."})
        retry_prompt = build_retry_prompt(state["lesson_plan"], fixed_data, issues)
        try:
            retry_result = await Runner.run(scene_agent, input=retry_prompt)
            retry_data, retry_err = parse_scene_json(retry_result.final_output)
            if retry_data:
                _, retry_issues, retry_fixed = validate_scene(retry_data)
                fixed_data = retry_fixed
                issues = retry_issues
                yield _sse("thinking", {"step": step, "content": f"重试后剩余 {len(retry_issues)} 个问题"})
        except Exception as e:
            logger.error("Scene validation retry failed: %s", e)

    scene_data = _assemble_images(fixed_data, state["image_results"])

    title = scene_data.get("title", state["plan_data"].get("title", "教学动画"))
    html_code = build_html(scene_data, title)
    state["html_code"] = html_code
    state["scene_data"] = scene_data

    dur = int((time.time() - t0) * 1000)
    yield _sse("step_done", {
        "step": step, "duration_ms": dur,
        "output": f"校验通过，生成 HTML {len(html_code)} 字符 (修复了 {len(issues)} 个问题)",
        "issues": issues,
        "object_count": len(scene_data.get("objects", [])),
        "step_count": len(scene_data.get("steps", [])),
    })

    # ==================== Final ====================
    total = int((time.time() - pipeline_start) * 1000)
    yield _sse("pipeline_done", {
        "intent": state["intent"],
        "params": state["params"],
        "html_code": state["html_code"],
        "total_time_ms": total,
        "image_count": sum(1 for r in state["image_results"] if r.get("success")),
        "error": state["error"],
    })

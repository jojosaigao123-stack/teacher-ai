# -*- coding: utf-8 -*-
"""Validate scene JSON against schema and apply auto-fixes for common issues."""

import json
import logging
import re
from typing import Any

from app.tools.scene_schema import (
    SUPPORTED_TYPES,
    SUPPORTED_EASINGS,
    SCENE_SCHEMA,
)

logger = logging.getLogger(__name__)


def extract_json_from_response(text: str) -> str:
    """Extract JSON from LLM response, stripping markdown fences and extra text."""
    text = text.strip()
    # Strip markdown code fences
    md_match = re.search(r'```(?:json)?\s*\n?(.*?)```', text, re.DOTALL)
    if md_match:
        text = md_match.group(1).strip()
    # Find the outermost { ... }
    start = text.find('{')
    if start == -1:
        return text
    depth = 0
    end = start
    for i in range(start, len(text)):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                end = i
                break
    return text[start:end + 1]


def parse_scene_json(text: str) -> tuple[dict | None, str]:
    """Parse LLM output into scene JSON dict. Returns (data, error_message)."""
    cleaned = extract_json_from_response(text)
    try:
        data = json.loads(cleaned)
        return data, ""
    except json.JSONDecodeError as e:
        return None, f"JSON 解析失败: {e}"


def validate_scene(data: dict) -> tuple[bool, list[str], dict]:
    """Validate scene JSON and auto-fix common issues.

    Returns (is_valid, issues, fixed_data).
    """
    issues: list[str] = []
    fixed = json.loads(json.dumps(data))  # deep copy

    # --- Required top-level fields ---
    for field in ["title", "canvas", "objects", "steps"]:
        if field not in fixed:
            issues.append(f"缺少必需字段: {field}")

    if issues:
        return False, issues, fixed

    # --- Canvas ---
    canvas = fixed.get("canvas", {})
    if "width" not in canvas:
        canvas["width"] = 800
        issues.append("canvas.width 缺失，已设为 800")
    if "height" not in canvas:
        canvas["height"] = 600
        issues.append("canvas.height 缺失，已设为 600")
    if "background" not in canvas:
        canvas["background"] = "#f0f4f8"
        issues.append("canvas.background 缺失，已设为 #f0f4f8")
    fixed["canvas"] = canvas

    # --- Objects ---
    objects = fixed.get("objects", [])
    if not objects:
        issues.append("objects 为空")
        return False, issues, fixed

    object_ids = set()
    for i, obj in enumerate(objects):
        oid = obj.get("id", "")
        if not oid:
            oid = f"obj_{i}"
            obj["id"] = oid
            issues.append(f"objects[{i}] 缺少 id，已设为 {oid}")

        if oid in object_ids:
            new_id = f"{oid}_{i}"
            obj["id"] = new_id
            issues.append(f"重复 id '{oid}'，已改为 {new_id}")
            oid = new_id
        object_ids.add(oid)

        otype = obj.get("type", "")
        if otype not in SUPPORTED_TYPES:
            issues.append(f"objects[{i}].type='{otype}' 不支持，已改为 rect")
            obj["type"] = "rect"

        if "props" not in obj:
            obj["props"] = {}
            issues.append(f"objects[{i}] 缺少 props，已添加空 props")

        if "initial" not in obj:
            obj["initial"] = {"x": 0, "y": 0, "opacity": 1, "scale": 1}
            issues.append(f"objects[{i}] 缺少 initial，已设默认值")
        else:
            ini = obj["initial"]
            if "x" not in ini:
                ini["x"] = 0
            if "y" not in ini:
                ini["y"] = 0

    # --- Steps ---
    steps = fixed.get("steps", [])
    if not steps:
        issues.append("steps 为空")
        return False, issues, fixed

    for si, step in enumerate(steps):
        if "step" not in step:
            step["step"] = si + 1
        if "title" not in step:
            step["title"] = f"步骤 {si + 1}"
            issues.append(f"steps[{si}] 缺少 title")
        if "narration" not in step:
            step["narration"] = ""
        if "duration" not in step:
            step["duration"] = 5
            issues.append(f"steps[{si}] 缺少 duration，已设为 5")
        if "animations" not in step:
            step["animations"] = []
            issues.append(f"steps[{si}] 缺少 animations")

        for ai, anim in enumerate(step.get("animations", [])):
            target = anim.get("target", "")
            if target not in object_ids:
                issues.append(f"steps[{si}].animations[{ai}].target='{target}' 不在 objects 中")

            if "to" not in anim or not anim["to"]:
                anim["to"] = {"opacity": 1}
                issues.append(f"steps[{si}].animations[{ai}] 缺少 to")

            if "duration" not in anim:
                anim["duration"] = 1.0
                issues.append(f"steps[{si}].animations[{ai}] 缺少 duration")

            if "delay" not in anim:
                anim["delay"] = 0

            easing = anim.get("easing", "easeInOutCubic")
            if easing not in SUPPORTED_EASINGS:
                anim["easing"] = "easeInOutCubic"
                issues.append(f"steps[{si}].animations[{ai}].easing='{easing}' 不支持，已改为 easeInOutCubic")

    # --- Assets ---
    if "assets" not in fixed:
        fixed["assets"] = {}

    # Determine severity
    fatal_issues = [i for i in issues if "不在 objects 中" in i or "为空" in i]
    is_valid = len(fatal_issues) == 0

    return is_valid, issues, fixed


def build_retry_prompt(original_input: str, data: dict | None, issues: list[str]) -> str:
    """Build a retry prompt for the SceneAgent when validation fails."""
    issue_text = "\n".join(f"- {i}" for i in issues)
    return (
        f"你上次的输出有以下问题：\n{issue_text}\n\n"
        f"请修正以上问题，重新输出完整的 JSON 场景描述。\n\n"
        f"原始需求：\n{original_input}"
    )

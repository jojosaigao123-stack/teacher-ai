# -*- coding: utf-8 -*-
"""Fixed HTML template that embeds the animation renderer + scene JSON data."""

import json
from pathlib import Path

_RENDERER_JS_PATH = Path(__file__).parent / "animation_renderer.js"
_RENDERER_JS_CACHE: str | None = None


def _get_renderer_js() -> str:
    global _RENDERER_JS_CACHE
    if _RENDERER_JS_CACHE is None:
        _RENDERER_JS_CACHE = _RENDERER_JS_PATH.read_text(encoding="utf-8")
    return _RENDERER_JS_CACHE


def build_html(scene_json: dict, title: str = "教学动画") -> str:
    """Build a complete, self-contained HTML file from scene JSON data.

    The HTML embeds the fixed renderer engine and injects the scene data.
    No LLM-generated code is executed — only our tested renderer.
    """
    renderer_js = _get_renderer_js()
    scene_str = json.dumps(scene_json, ensure_ascii=False, indent=2)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  html, body {{ width: 100%; height: 100%; overflow: hidden; }}
  #animation-container {{ width: 100%; height: 100%; }}
</style>
</head>
<body>
<div id="animation-container"></div>
<script id="scene-data" type="application/json">
{scene_str}
</script>
<script>
{renderer_js}
</script>
</body>
</html>"""

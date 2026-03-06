# -*- coding: utf-8 -*-
"""Post-process LLM-generated HTML to fix common p5.js issues."""

import re
import logging

logger = logging.getLogger(__name__)

P5_RESERVED_AS_VARS = {
    "scale", "rotate", "translate", "push", "pop", "fill", "stroke",
    "text", "image", "color", "line", "arc", "rect", "circle", "ellipse",
    "point", "random", "noise", "map", "dist", "lerp",
}

RENAME_MAP = {
    "scale": "myScale",
    "rotate": "myRotation",
    "translate": "myTranslate",
    "push": "myPush",
    "pop": "myPop",
    "fill": "myFill",
    "stroke": "myStroke",
    "text": "myText",
    "image": "myImage",
    "color": "myColor",
    "line": "myLine",
    "arc": "myArc",
    "rect": "myRect",
    "circle": "myCircle",
    "ellipse": "myEllipse",
    "point": "myPoint",
    "random": "myRandom",
    "noise": "myNoise",
    "map": "myMap",
    "dist": "myDist",
    "lerp": "myLerp",
}


def _fix_variable_conflicts(js_code: str) -> str:
    """Find and rename variables that conflict with p5.js built-in functions."""
    fixed = js_code
    for reserved in P5_RESERVED_AS_VARS:
        pattern = rf'(?:let|var|const)\s+{reserved}\s*[=;,]'
        if re.search(pattern, fixed):
            replacement = RENAME_MAP.get(reserved, f"my{reserved.capitalize()}")
            logger.warning("Renaming variable '%s' -> '%s' (p5.js conflict)", reserved, replacement)
            fixed = re.sub(
                rf'\b{reserved}\b(?=\s*[=;,\]\)])',
                replacement,
                fixed
            )
            fixed = re.sub(
                rf'(?:let|var|const)\s+{replacement}',
                f'let {replacement}',
                fixed
            )
    return fixed


def ensure_safe_html(html: str, title: str = "教学动画") -> str:
    """Fix common issues in LLM-generated p5.js HTML."""
    fixed = html

    if 'canvas-container' not in fixed and 'canvas.parent' in fixed:
        fixed = fixed.replace(
            "<body>",
            '<body>\n<div id="canvas-container"></div>',
            1
        )
        logger.warning("Added missing canvas-container div")

    if 'id="narration"' not in fixed and 'narration' in fixed:
        fixed = fixed.replace(
            "</body>",
            '<div id="narration"></div>\n</body>',
            1
        )

    if 'id="controls"' not in fixed and ('prevStep' in fixed or 'nextStep' in fixed):
        fixed = fixed.replace(
            "<body>",
            '<body>\n<div id="controls"></div>',
            1
        )

    script_match = re.search(r'(<script[^>]*>)(.*?)(</script>)', fixed, re.DOTALL)
    if script_match:
        js_code = script_match.group(2)
        fixed_js = _fix_variable_conflicts(js_code)
        if fixed_js != js_code:
            fixed = fixed[:script_match.start(2)] + fixed_js + fixed[script_match.end(2):]

    return fixed

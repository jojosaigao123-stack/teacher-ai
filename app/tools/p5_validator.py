# -*- coding: utf-8 -*-
"""p5.js HTML validator with enhanced checks."""

import re

P5_RESERVED = {
    "scale", "rotate", "translate", "push", "pop", "fill", "stroke",
    "text", "image", "color", "line", "arc", "rect", "circle", "ellipse",
    "point", "random", "noise", "map", "dist", "lerp", "sin", "cos", "tan",
    "abs", "min", "max", "width", "height", "key", "frameCount",
    "triangle", "quad", "vertex", "bezier", "curve",
}


def validate_html(html: str) -> dict:
    """Validate generated p5.js HTML for common issues."""
    issues = []

    if "<!DOCTYPE html>" not in html and "<html" not in html:
        issues.append("Missing HTML document structure")

    if "p5.js" not in html and "p5.min.js" not in html:
        issues.append("Missing p5.js library import")

    if "function setup()" not in html and "function setup ()" not in html:
        issues.append("Missing p5.js setup() function")

    if "function draw()" not in html and "function draw ()" not in html:
        issues.append("Missing p5.js draw() function")

    if "createCanvas" not in html:
        issues.append("Missing createCanvas() call")

    if "background(" not in html:
        issues.append("Missing background() in draw - may cause frame stacking")

    if "{{IMAGE_STEP_" in html:
        issues.append("Unreplaced image placeholders found in HTML")

    script_match = re.search(r"<script[^>]*>(.*?)</script>", html, re.DOTALL)
    if script_match:
        js_code = script_match.group(1)

        var_declarations = re.findall(
            r'(?:let|var|const)\s+(\w+)', js_code
        )
        param_declarations = re.findall(
            r'function\s+\w+\s*\(([^)]*)\)', js_code
        )
        all_params = []
        for params_str in param_declarations:
            all_params.extend(p.strip().split("=")[0].strip() for p in params_str.split(",") if p.strip())

        all_names = set(var_declarations) | set(all_params)
        conflicts = all_names & P5_RESERVED
        if conflicts:
            issues.append(f"Variable names conflict with p5.js built-ins: {', '.join(sorted(conflicts))}")

    bracket_count = html.count("{") - html.count("}")
    if abs(bracket_count) > 2:
        issues.append(f"Mismatched braces: count differs by {bracket_count}")

    paren_count = html.count("(") - html.count(")")
    if abs(paren_count) > 2:
        issues.append(f"Mismatched parentheses: count differs by {paren_count}")

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "has_interaction": any(w in html for w in ["mousePressed", "mouseClicked", "mouseDragged", "keyPressed"]),
        "has_steps": "currentStep" in html or "step" in html.lower(),
        "has_animation": any(w in html for w in ["lerp(", "sin(", "cos(", "animProgress", "velocity", "gravity", "+=", "-="]),
        "line_count": html.count("\n") + 1,
    }


def extract_html_from_response(text: str) -> str:
    """Extract HTML code from LLM response that might contain markdown."""
    match = re.search(r"```html?\s*\n(.*?)```", text, re.DOTALL)
    if match:
        return match.group(1).strip()

    stripped = text.strip()
    if stripped.startswith("<!DOCTYPE") or stripped.startswith("<html"):
        return stripped

    return text

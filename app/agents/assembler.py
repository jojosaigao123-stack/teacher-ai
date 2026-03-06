# -*- coding: utf-8 -*-
"""Assembler: replace image placeholders in HTML with actual URLs."""

import re
import logging

logger = logging.getLogger(__name__)


def assemble_html(html_code: str, image_results: list[dict]) -> str:
    """Replace {{IMAGE_STEP_N}} placeholders with real image URLs.

    Args:
        html_code: HTML with {{IMAGE_STEP_1}}, {{IMAGE_STEP_2}} ... placeholders
        image_results: list of dicts from image_gen, each with 'step' and 'serve_path'/'url'

    Returns:
        Final HTML with image URLs substituted
    """
    step_url_map: dict[int, str] = {}
    for img in image_results:
        step = img.get("step", 0)
        url = img.get("serve_path") or img.get("url") or ""
        if url:
            step_url_map[step] = url

    def replace_placeholder(match):
        step_num = int(match.group(1))
        url = step_url_map.get(step_num, "")
        if not url:
            logger.warning("No image for step %d, using fallback", step_num)
            url = (
                "data:image/svg+xml,%3Csvg xmlns=%22http://www.w3.org/2000/svg%22 "
                "width=%22400%22 height=%22300%22%3E%3Crect fill=%22%23e5e7eb%22 "
                "width=%22400%22 height=%22300%22/%3E%3Ctext x=%22200%22 y=%22150%22 "
                "text-anchor=%22middle%22 fill=%22%236b7280%22 font-size=%2216%22%3E"
                f"Step {step_num}%3C/text%3E%3C/svg%3E"
            )
        return url

    result = re.sub(r"\{\{IMAGE_STEP_(\d+)\}\}", replace_placeholder, html_code)

    replaced = len(step_url_map)
    total_placeholders = len(re.findall(r"\{\{IMAGE_STEP_\d+\}\}", html_code))
    logger.info("Assembled HTML: %d/%d placeholders replaced", replaced, total_placeholders)

    return result

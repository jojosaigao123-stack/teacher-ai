# -*- coding: utf-8 -*-
"""Code fix API: receive runtime errors, call Reviewer LLM to fix."""

import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agents import Runner
from app.agents.reviewer import reviewer_agent
from app.tools.p5_validator import extract_html_from_response
from app.tools.html_wrapper import ensure_safe_html

logger = logging.getLogger(__name__)
router = APIRouter()


class FixRequest(BaseModel):
    html_code: str
    errors: str


class FixResponse(BaseModel):
    fixed_html: str
    fixed: bool
    message: str


@router.post("/api/chat/fix", response_model=FixResponse)
async def fix_code(req: FixRequest):
    """Receive runtime errors from the frontend sandbox, fix with Reviewer LLM."""
    if not req.html_code or not req.errors:
        raise HTTPException(status_code=400, detail="html_code and errors are required")

    logger.info("Fix request: errors=%s", req.errors[:200])

    fix_input = (
        f"以下 p5.js HTML 代码在浏览器中运行时报错：\n\n"
        f"## 运行时错误\n{req.errors}\n\n"
        f"## 原始代码\n{req.html_code}\n\n"
        f"请修复所有错误，输出修复后的完整 HTML 代码。"
    )

    try:
        result = await Runner.run(reviewer_agent, input=fix_input)
        fixed_html = extract_html_from_response(result.final_output)

        if len(fixed_html) < 100:
            return FixResponse(fixed_html="", fixed=False, message="Reviewer output too short")

        fixed_html = ensure_safe_html(fixed_html)

        logger.info("Fix success: %d -> %d chars", len(req.html_code), len(fixed_html))
        return FixResponse(fixed_html=fixed_html, fixed=True, message="Fixed successfully")

    except Exception as e:
        logger.error("Fix failed: %s", e)
        return FixResponse(fixed_html="", fixed=False, message=str(e))

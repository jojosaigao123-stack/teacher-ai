# -*- coding: utf-8 -*-
"""Chat API endpoint with SSE streaming."""

import logging
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.agents.pipeline import run_animation_pipeline_stream

logger = logging.getLogger(__name__)
router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    user_id: str = "anonymous"


@router.post("/api/chat/stream")
async def chat_stream(req: ChatRequest):
    """SSE streaming endpoint for animation generation pipeline."""
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="message is required")

    async def event_generator():
        try:
            async for event in run_animation_pipeline_stream(req.message):
                yield event
        except Exception as e:
            logger.exception("Pipeline SSE error")
            import json
            yield f"event: error\ndata: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

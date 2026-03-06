# -*- coding: utf-8 -*-
"""Image generation tool using DashScope wanx2.1-t2i-plus."""

import asyncio
import logging
import os
import uuid
from http import HTTPStatus
from pathlib import Path
from typing import Optional

import requests
import dashscope
from dashscope import ImageSynthesis

from app.agents.config import QWEN_API_KEY

logger = logging.getLogger(__name__)

dashscope.api_key = QWEN_API_KEY

NEGATIVE_PROMPT = "text, watermark, low quality, blurry, deformed, ugly, duplicate"
IMAGE_MODEL = "wanx2.1-t2i-plus"
IMAGE_SIZE = "1024*1024"
ANIMATIONS_DIR = Path(__file__).parent.parent.parent / "data" / "animations"


MAX_RETRIES = 3
RETRY_BASE_DELAY = 2.0


def _generate_one_sync(prompt: str, negative: str, size: str) -> Optional[str]:
    """Synchronous single image generation with retry, returns URL or None."""
    import time as _time
    for attempt in range(MAX_RETRIES):
        try:
            rsp = ImageSynthesis.call(
                model=IMAGE_MODEL,
                prompt=prompt,
                negative_prompt=negative,
                n=1,
                size=size,
            )
            if rsp.status_code == HTTPStatus.OK and rsp.output.results:
                return rsp.output.results[0].url
            if rsp.status_code == 429:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning("Rate limited, retry %d/%d after %.1fs", attempt + 1, MAX_RETRIES, delay)
                _time.sleep(delay)
                continue
            logger.error("Image gen failed: code=%s msg=%s", rsp.status_code, rsp.message)
            return None
        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "RateQuota" in err_str:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning("Rate limited (exception), retry %d/%d after %.1fs", attempt + 1, MAX_RETRIES, delay)
                _time.sleep(delay)
                continue
            logger.error("Image gen exception: %s", e)
            return None
    logger.error("Image gen exhausted all retries for prompt: %s", prompt[:60])
    return None


def _download_image(url: str, save_path: Path) -> bool:
    """Download image from URL to local path."""
    try:
        resp = requests.get(url, timeout=30)
        if resp.status_code == 200:
            save_path.parent.mkdir(parents=True, exist_ok=True)
            save_path.write_bytes(resp.content)
            return True
        logger.error("Download failed: status=%s url=%s", resp.status_code, url)
        return False
    except Exception as e:
        logger.error("Download exception: %s", e)
        return False


async def generate_one_image(prompt: str, session_id: str, step_index: int) -> dict:
    """Generate a single image asynchronously.

    Returns dict: {step, prompt, url, local_path, success}
    """
    result = {
        "step": step_index,
        "prompt": prompt,
        "url": None,
        "local_path": None,
        "success": False,
    }

    url = await asyncio.to_thread(
        _generate_one_sync, prompt, NEGATIVE_PROMPT, IMAGE_SIZE
    )
    if not url:
        return result

    result["url"] = url

    local_dir = ANIMATIONS_DIR / session_id
    filename = f"step_{step_index}_{uuid.uuid4().hex[:8]}.png"
    local_path = local_dir / filename

    downloaded = await asyncio.to_thread(_download_image, url, local_path)
    if downloaded:
        result["local_path"] = str(local_path)
        result["success"] = True
        result["serve_path"] = f"http://localhost:8080/images/{session_id}/{filename}"
    else:
        result["serve_path"] = url

    return result


MAX_CONCURRENT = 2
_semaphore = asyncio.Semaphore(MAX_CONCURRENT)


async def _rate_limited_generate(prompt: str, session_id: str, step_index: int) -> dict:
    async with _semaphore:
        return await generate_one_image(prompt, session_id, step_index)


async def generate_images_parallel(
    image_prompts: list[dict], session_id: str
) -> list[dict]:
    """Generate multiple images with concurrency limit.

    Args:
        image_prompts: list of {"step": int, "prompt": str}
        session_id: unique session ID for file storage

    Returns:
        list of result dicts from generate_one_image
    """
    tasks = [
        _rate_limited_generate(p["prompt"], session_id, p["step"])
        for p in image_prompts
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    final = []
    for i, r in enumerate(results):
        if isinstance(r, Exception):
            logger.error("Image gen task %d exception: %s", i, r)
            final.append({
                "step": image_prompts[i]["step"],
                "prompt": image_prompts[i]["prompt"],
                "url": None,
                "local_path": None,
                "success": False,
                "error": str(r),
            })
        else:
            final.append(r)

    return final

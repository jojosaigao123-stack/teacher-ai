# -*- coding: utf-8 -*-
"""Quick test: verify wanx2.1-t2i-plus image generation works."""
import os
import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")
os.environ.setdefault("DASHSCOPE_API_KEY", os.environ.get("QWEN_API_KEY", ""))

from http import HTTPStatus
from dashscope import ImageSynthesis

print("Testing wanx2.1-t2i-plus ...")
rsp = ImageSynthesis.call(
    model="wanx2.1-t2i-plus",
    prompt="A cute cartoon apple on a clean white background, flat vector style, simple",
    negative_prompt="text, watermark, low quality, blurry, deformed",
    n=1,
    size="512*512",
)

if rsp.status_code == HTTPStatus.OK:
    url = rsp.output.results[0].url
    print(f"SUCCESS! Image URL: {url}")
else:
    print(f"FAILED: code={rsp.status_code}, message={rsp.message}")

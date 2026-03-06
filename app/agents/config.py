# -*- coding: utf-8 -*-
"""Qwen model configuration for OpenAI Agents SDK."""

import os
from pathlib import Path

from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import set_tracing_disabled
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel

load_dotenv(Path(__file__).parent.parent.parent / ".env")
set_tracing_disabled(True)

QWEN_API_KEY = os.environ["QWEN_API_KEY"]
QWEN_BASE_URL = os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
QWEN_MODEL = os.getenv("QWEN_MODEL", "qwen-max")

NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "teacher_ai_2026")

_qwen_client = AsyncOpenAI(api_key=QWEN_API_KEY, base_url=QWEN_BASE_URL)


def get_model(model_name: str | None = None) -> OpenAIChatCompletionsModel:
    return OpenAIChatCompletionsModel(
        model=model_name or QWEN_MODEL,
        openai_client=_qwen_client,
    )

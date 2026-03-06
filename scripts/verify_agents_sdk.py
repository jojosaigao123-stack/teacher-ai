# -*- coding: utf-8 -*-
"""Verify OpenAI Agents SDK works with Qwen."""
import asyncio
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from agents import Agent, Runner, set_tracing_disabled
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel
from openai import AsyncOpenAI

set_tracing_disabled(True)

import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent.parent / ".env")

qwen_client = AsyncOpenAI(
    api_key=os.environ["QWEN_API_KEY"],
    base_url=os.getenv("QWEN_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
)
qwen_model = OpenAIChatCompletionsModel(model="qwen-plus", openai_client=qwen_client)

test_agent = Agent(
    name="TestAgent",
    instructions="You are a helpful math teacher. Reply in Chinese.",
    model=qwen_model,
)

async def main():
    result = await Runner.run(test_agent, input="什么是集合？用一句话回答。")
    print(f"Agent output: {result.final_output}")
    print("OK - Agents SDK + Qwen works!")

asyncio.run(main())

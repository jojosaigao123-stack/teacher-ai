# -*- coding: utf-8 -*-
"""CodeGenAgent: Generate p5.js interactive HTML."""

from agents import Agent, ModelSettings
from app.agents.config import get_model
from app.prompts import get_system_prompt

codegen_agent = Agent(
    name="CodeGenAgent",
    instructions=get_system_prompt("codegen"),
    model=get_model(),
    model_settings=ModelSettings(temperature=0.2),
    output_type=None,
)

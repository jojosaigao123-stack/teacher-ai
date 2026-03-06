# -*- coding: utf-8 -*-
"""ReviewerAgent: Review and fix generated HTML code."""

from agents import Agent, ModelSettings
from app.agents.config import get_model
from app.prompts import get_system_prompt

reviewer_agent = Agent(
    name="ReviewerAgent",
    instructions=get_system_prompt("reviewer"),
    model=get_model(),
    model_settings=ModelSettings(temperature=0.1),
    output_type=None,
)

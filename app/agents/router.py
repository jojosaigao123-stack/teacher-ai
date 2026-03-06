# -*- coding: utf-8 -*-
"""RouterAgent: Classify user intent."""

from agents import Agent
from app.agents.config import get_model
from app.prompts import get_system_prompt

router_agent = Agent(
    name="RouterAgent",
    instructions=get_system_prompt("router"),
    model=get_model(),
    output_type=None,
)

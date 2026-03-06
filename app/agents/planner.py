# -*- coding: utf-8 -*-
"""PlannerAgent: Design animation storyboard."""

from agents import Agent
from app.agents.config import get_model
from app.prompts import get_system_prompt

planner_agent = Agent(
    name="PlannerAgent",
    instructions=get_system_prompt("planner"),
    model=get_model(),
    output_type=None,
)

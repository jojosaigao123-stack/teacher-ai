# -*- coding: utf-8 -*-
"""SceneAgent: Output structured JSON scene description (no code generation)."""

from agents import Agent, ModelSettings
from app.agents.config import get_model
from app.prompts import get_system_prompt

scene_agent = Agent(
    name="SceneAgent",
    instructions=get_system_prompt("scene"),
    model=get_model(),
    model_settings=ModelSettings(temperature=0.3),
    output_type=None,
)

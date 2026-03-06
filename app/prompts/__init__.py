# -*- coding: utf-8 -*-
"""Prompt template loader."""

import yaml
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent


def load_prompt(name: str) -> dict:
    """Load a YAML prompt template by name (without extension)."""
    path = PROMPTS_DIR / f"{name}.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_system_prompt(name: str) -> str:
    """Get the system prompt string for an agent."""
    data = load_prompt(name)
    return data.get("system", "")

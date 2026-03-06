# -*- coding: utf-8 -*-
"""Agent configuration API - for the visual editor."""

import json
import yaml
from pathlib import Path
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter()

WORKFLOW_FILE = Path(__file__).parent.parent.parent / "data" / "workflow_config.json"
PROMPTS_DIR = Path(__file__).parent.parent / "prompts"

DEFAULT_WORKFLOW = {
    "nodes": [
        {"id": "router", "type": "agent", "label": "RouterAgent", "prompt": "router", "position": {"x": 250, "y": 0}},
        {"id": "neo4j_query", "type": "tool", "label": "Neo4jQuery", "prompt": "", "position": {"x": 250, "y": 120}},
        {"id": "planner", "type": "agent", "label": "PlannerAgent", "prompt": "planner", "position": {"x": 250, "y": 240}},
        {"id": "image_gen", "type": "tool", "label": "ImageGen", "prompt": "", "position": {"x": 100, "y": 380}},
        {"id": "scene_gen", "type": "agent", "label": "SceneAgent", "prompt": "scene", "position": {"x": 400, "y": 380}},
        {"id": "validator", "type": "tool", "label": "Validator", "prompt": "", "position": {"x": 250, "y": 520}},
    ],
    "edges": [
        {"source": "router", "target": "neo4j_query"},
        {"source": "neo4j_query", "target": "planner"},
        {"source": "planner", "target": "image_gen"},
        {"source": "planner", "target": "scene_gen"},
        {"source": "image_gen", "target": "validator"},
        {"source": "scene_gen", "target": "validator"},
    ],
}


class WorkflowConfig(BaseModel):
    nodes: list
    edges: list


@router.get("/api/agents/workflow")
async def get_workflow():
    if WORKFLOW_FILE.exists():
        return json.loads(WORKFLOW_FILE.read_text(encoding="utf-8"))
    return DEFAULT_WORKFLOW


@router.post("/api/agents/workflow")
async def save_workflow(config: WorkflowConfig):
    WORKFLOW_FILE.parent.mkdir(parents=True, exist_ok=True)
    WORKFLOW_FILE.write_text(
        json.dumps(config.dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {"status": "saved"}


# ---- Prompt CRUD ----

@router.get("/api/prompts")
async def list_prompts():
    """List all available prompt templates."""
    result = []
    for f in sorted(PROMPTS_DIR.glob("*.yaml")):
        try:
            data = yaml.safe_load(f.read_text(encoding="utf-8"))
            result.append({
                "name": f.stem,
                "title": data.get("name", f.stem),
                "version": data.get("version", ""),
                "description": data.get("description", ""),
            })
        except Exception:
            result.append({"name": f.stem, "title": f.stem, "version": "", "description": ""})
    return result


@router.get("/api/prompts/{name}")
async def get_prompt(name: str):
    """Get a prompt template by name."""
    path = PROMPTS_DIR / f"{name}.yaml"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Prompt '{name}' not found")
    content = path.read_text(encoding="utf-8")
    data = yaml.safe_load(content)
    return {"name": name, "raw_yaml": content, "parsed": data}


class PromptUpdate(BaseModel):
    raw_yaml: str


@router.put("/api/prompts/{name}")
async def update_prompt(name: str, body: PromptUpdate):
    """Update a prompt template."""
    path = PROMPTS_DIR / f"{name}.yaml"
    try:
        yaml.safe_load(body.raw_yaml)
    except yaml.YAMLError as e:
        raise HTTPException(status_code=400, detail=f"Invalid YAML: {e}")
    path.write_text(body.raw_yaml, encoding="utf-8")
    return {"status": "saved", "name": name}


@router.post("/api/prompts/{name}")
async def create_prompt(name: str, body: PromptUpdate):
    """Create a new prompt template."""
    path = PROMPTS_DIR / f"{name}.yaml"
    if path.exists():
        raise HTTPException(status_code=409, detail=f"Prompt '{name}' already exists")
    try:
        yaml.safe_load(body.raw_yaml)
    except yaml.YAMLError as e:
        raise HTTPException(status_code=400, detail=f"Invalid YAML: {e}")
    path.write_text(body.raw_yaml, encoding="utf-8")
    return {"status": "created", "name": name}

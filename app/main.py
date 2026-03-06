# -*- coding: utf-8 -*-
"""FastAPI main application."""

import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from app.api.chat import router as chat_router
from app.api.agents_config import router as agents_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Teacher AI - Animation Agent System", version="3.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(agents_router)

ANIMATIONS_DIR = Path(__file__).parent.parent / "data" / "animations"
ANIMATIONS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/images", StaticFiles(directory=ANIMATIONS_DIR), name="animation-images")

FRONTEND_DIR = Path(__file__).parent.parent / "frontend" / "dist"

if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="static-assets")

    @app.get("/")
    async def serve_index():
        return FileResponse(FRONTEND_DIR / "index.html")

    @app.get("/vite.svg")
    async def serve_vite_svg():
        return FileResponse(FRONTEND_DIR / "vite.svg")

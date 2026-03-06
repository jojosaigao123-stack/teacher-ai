"""FastAPI application for the document ingestion system."""

import os
import logging
import shutil
from pathlib import Path
from datetime import datetime

from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from .config import UPLOAD_DIR, MAX_FILE_SIZE, SUPPORTED_EXTENSIONS
from .extractors import extract_text
from .llm_extractor import extract_knowledge
from .graph_writer import (
    record_ingestion,
    update_ingestion,
    write_knowledge_to_neo4j,
    get_graph_stats,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Teacher AI - Knowledge Ingestion", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(UPLOAD_DIR, exist_ok=True)

UPLOAD_PAGE = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Knowledge Ingestion System</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    min-height: 100vh; display: flex; align-items: center; justify-content: center;
  }
  .container {
    background: white; border-radius: 16px; padding: 40px;
    max-width: 600px; width: 90%; box-shadow: 0 20px 60px rgba(0,0,0,0.3);
  }
  h1 { color: #333; margin-bottom: 8px; font-size: 24px; }
  .subtitle { color: #666; margin-bottom: 24px; font-size: 14px; }
  .upload-area {
    border: 2px dashed #ccc; border-radius: 12px; padding: 40px 20px;
    text-align: center; cursor: pointer; transition: all 0.3s;
    margin-bottom: 20px; position: relative;
  }
  .upload-area:hover { border-color: #667eea; background: #f8f9ff; }
  .upload-area.dragover { border-color: #667eea; background: #eef0ff; }
  .upload-icon { font-size: 48px; margin-bottom: 12px; }
  .upload-text { color: #666; font-size: 14px; }
  .upload-text strong { color: #667eea; }
  input[type="file"] { display: none; }
  .file-info {
    background: #f0f0f0; border-radius: 8px; padding: 12px 16px;
    margin-bottom: 16px; display: none; font-size: 14px; color: #333;
  }
  .file-info .name { font-weight: 600; }
  .file-info .size { color: #888; }
  button {
    width: 100%; padding: 14px; border: none; border-radius: 8px;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white; font-size: 16px; font-weight: 600; cursor: pointer;
    transition: opacity 0.3s;
  }
  button:hover { opacity: 0.9; }
  button:disabled { opacity: 0.5; cursor: not-allowed; }
  .result {
    margin-top: 20px; padding: 16px; border-radius: 8px; font-size: 14px;
    display: none; white-space: pre-wrap; line-height: 1.6;
  }
  .result.success { background: #e8f5e9; color: #2e7d32; }
  .result.error { background: #fbe9e7; color: #c62828; }
  .result.processing { background: #e3f2fd; color: #1565c0; }
  .stats {
    margin-top: 20px; padding: 16px; background: #f5f5f5;
    border-radius: 8px; font-size: 13px; color: #555;
  }
  .stats h3 { margin-bottom: 8px; font-size: 14px; color: #333; }
  .spinner {
    display: inline-block; width: 16px; height: 16px;
    border: 2px solid #ccc; border-top-color: #1565c0;
    border-radius: 50%; animation: spin 0.8s linear infinite;
    vertical-align: middle; margin-right: 6px;
  }
  @keyframes spin { to { transform: rotate(360deg); } }
  .formats { font-size: 12px; color: #999; margin-top: 8px; }
</style>
</head>
<body>
<div class="container">
  <h1>Knowledge Ingestion System</h1>
  <p class="subtitle">Upload educational documents to build the knowledge graph</p>

  <div class="upload-area" id="dropArea" onclick="document.getElementById('fileInput').click()">
    <div class="upload-icon">📄</div>
    <div class="upload-text">
      Drag & drop or <strong>click to browse</strong>
    </div>
    <div class="formats">PDF / Word / Excel / PNG / JPG</div>
  </div>

  <input type="file" id="fileInput" accept=".pdf,.docx,.doc,.xlsx,.xls,.png,.jpg,.jpeg,.bmp,.tiff">

  <div class="file-info" id="fileInfo">
    <span class="name" id="fileName"></span>
    <span class="size" id="fileSize"></span>
  </div>

  <button id="uploadBtn" disabled onclick="uploadFile()">Upload & Extract Knowledge</button>

  <div class="result" id="result"></div>
  <div class="stats" id="stats"></div>
</div>

<script>
const dropArea = document.getElementById('dropArea');
const fileInput = document.getElementById('fileInput');
const fileInfo = document.getElementById('fileInfo');
const uploadBtn = document.getElementById('uploadBtn');
const resultDiv = document.getElementById('result');
const statsDiv = document.getElementById('stats');

let selectedFile = null;

['dragenter','dragover'].forEach(e => {
  dropArea.addEventListener(e, ev => { ev.preventDefault(); dropArea.classList.add('dragover'); });
});
['dragleave','drop'].forEach(e => {
  dropArea.addEventListener(e, ev => { ev.preventDefault(); dropArea.classList.remove('dragover'); });
});
dropArea.addEventListener('drop', e => {
  if (e.dataTransfer.files.length) selectFile(e.dataTransfer.files[0]);
});
fileInput.addEventListener('change', () => {
  if (fileInput.files.length) selectFile(fileInput.files[0]);
});

function selectFile(file) {
  selectedFile = file;
  document.getElementById('fileName').textContent = file.name;
  document.getElementById('fileSize').textContent = ` (${(file.size/1024/1024).toFixed(2)} MB)`;
  fileInfo.style.display = 'block';
  uploadBtn.disabled = false;
}

async function uploadFile() {
  if (!selectedFile) return;
  uploadBtn.disabled = true;
  uploadBtn.textContent = 'Processing...';
  resultDiv.className = 'result processing';
  resultDiv.style.display = 'block';
  resultDiv.innerHTML = '<span class="spinner"></span> Extracting text and knowledge points...';

  const form = new FormData();
  form.append('file', selectedFile);

  try {
    const res = await fetch('/api/ingest', { method: 'POST', body: form });
    const data = await res.json();
    if (res.ok) {
      resultDiv.className = 'result success';
      resultDiv.textContent = JSON.stringify(data, null, 2);
    } else {
      resultDiv.className = 'result error';
      resultDiv.textContent = data.detail || JSON.stringify(data);
    }
  } catch (e) {
    resultDiv.className = 'result error';
    resultDiv.textContent = 'Network error: ' + e.message;
  }

  uploadBtn.disabled = false;
  uploadBtn.textContent = 'Upload & Extract Knowledge';
  loadStats();
}

async function loadStats() {
  try {
    const res = await fetch('/api/stats');
    const data = await res.json();
    statsDiv.innerHTML = `<h3>Knowledge Graph Stats</h3>` +
      `Knowledge Points: ${data.total_knowledge_points}\\n` +
      `Relations: ${data.total_relations}\\n` +
      `Subjects: ${data.subjects.join(', ') || 'none yet'}`;
    statsDiv.style.display = 'block';
  } catch(e) {}
}

loadStats();
</script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
async def index():
    return UPLOAD_PAGE


@app.post("/api/ingest")
async def ingest_document(file: UploadFile = File(...)):
    ext = Path(file.filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type: {ext}")

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(400, f"File too large (max {MAX_FILE_SIZE // 1024 // 1024}MB)")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = f"{timestamp}_{file.filename}"
    file_path = os.path.join(UPLOAD_DIR, safe_name)
    with open(file_path, "wb") as f:
        f.write(content)

    ingestion_id = record_ingestion(file.filename, ext, len(content))

    try:
        logger.info("Extracting text from: %s", file.filename)
        text = extract_text(file_path)
        text_preview = text[:500] + "..." if len(text) > 500 else text
        logger.info("Extracted %d characters", len(text))

        logger.info("Running LLM knowledge extraction...")
        extraction = extract_knowledge(text)

        if extraction.errors:
            logger.warning("Extraction validation warnings: %s", extraction.errors)

        if extraction.knowledge_points:
            logger.info("Writing %d KPs and %d relations to Neo4j",
                        len(extraction.knowledge_points), len(extraction.relations))
            stats = write_knowledge_to_neo4j(
                extraction.knowledge_points, extraction.relations
            )
        else:
            stats = {"nodes_merged": 0, "relations_created": 0}

        update_ingestion(
            ingestion_id,
            status="completed",
            knowledge_count=len(extraction.knowledge_points),
            extracted_text=text[:10000],
        )

        return {
            "status": "success",
            "ingestion_id": ingestion_id,
            "file": file.filename,
            "text_length": len(text),
            "text_preview": text_preview,
            "knowledge_points": len(extraction.knowledge_points),
            "relations": len(extraction.relations),
            "graph_write_stats": stats,
            "validation_warnings": extraction.errors,
            "extracted_data": {
                "knowledge_points": extraction.knowledge_points,
                "relations": extraction.relations,
            },
        }

    except ValueError as e:
        if "LLM_API_KEY" in str(e):
            update_ingestion(ingestion_id, status="completed_text_only",
                             extracted_text=text[:10000] if 'text' in dir() else None,
                             error_message=str(e))
            return {
                "status": "text_extracted_only",
                "ingestion_id": ingestion_id,
                "file": file.filename,
                "text_length": len(text) if 'text' in dir() else 0,
                "text_preview": text[:500] if 'text' in dir() else "",
                "message": "Text extracted successfully, but LLM API key not configured. "
                           "Set LLM_API_KEY env variable to enable knowledge extraction.",
            }
        raise

    except Exception as e:
        logger.exception("Ingestion failed for %s", file.filename)
        update_ingestion(ingestion_id, status="failed", error_message=str(e))
        raise HTTPException(500, f"Ingestion failed: {e}")


@app.get("/api/stats")
async def stats():
    try:
        return get_graph_stats()
    except Exception as e:
        logger.exception("Failed to get stats")
        return {"total_knowledge_points": 0, "total_relations": 0, "subjects": [], "error": str(e)}


@app.get("/api/ingestions")
async def list_ingestions():
    from .graph_writer import get_pg_conn
    with get_pg_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """SELECT id, filename, file_type, file_size, status,
                      knowledge_count, error_message, created_at, completed_at
               FROM document_ingestions ORDER BY created_at DESC LIMIT 50"""
        )
        columns = [desc[0] for desc in cur.description]
        rows = [dict(zip(columns, row)) for row in cur.fetchall()]
        cur.close()
        return rows

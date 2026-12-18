"""Screenshot Memory backend — zero-cost stack.

Run:  uvicorn app:app --host 0.0.0.0 --port 8000

Endpoints:
  POST /ingest   multipart: image file (+ optional captured_at, source_app,
                 ocr_text from on-device ML Kit). Header: X-API-Key.
  GET  /search?q=train+ticket&category=ticket
  GET  /items?limit=50
  GET  /health
"""
from __future__ import annotations

from typing import Optional

import os
import time


def _load_dotenv():
    """Load KEY=VALUE lines from a .env file next to this file.

    Stdlib only (no python-dotenv dependency). Real environment
    variables win over .env values.
    """
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    try:
        with open(path) as f:
            lines = f.readlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

import db
import extractor
import sheets_sync
from home_html import HOME_HTML

API_KEY = os.environ.get("INGEST_API_KEY", "")
IMAGE_DIR = os.path.join(os.path.dirname(__file__), "images")
os.makedirs(IMAGE_DIR, exist_ok=True)

app = FastAPI(title="Screenshot Memory")
db.init_db()


def _check_key(x_api_key: Optional[str], key: Optional[str] = None) -> None:
    # Header for the app; ?key= for browser <img> tags that can't set headers.
    if API_KEY and x_api_key != API_KEY and key != API_KEY:
        raise HTTPException(401, "bad or missing X-API-Key")


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/ingest")
async def ingest(
    image: UploadFile = File(...),
    captured_at: str = Form(""),
    source_app: str = Form(""),
    ocr_text: str = Form(""),
    x_api_key: Optional[str] = Header(None),
):
    _check_key(x_api_key)
    data = await image.read()
    ext = os.path.splitext(image.filename or "shot.png")[1] or ".png"
    fname = f"{int(time.time())}{ext}"
    path = os.path.join(IMAGE_DIR, fname)
    with open(path, "wb") as f:
        f.write(data)

    record = extractor.extract(data, image.content_type or "image/png",
                               ocr_text=ocr_text or None)
    item_id = db.add_item(captured_at, source_app, path, record.to_dict())
    item = {"id": item_id, "captured_at": captured_at, "source_app": source_app,
            **record.to_dict()}
    if sheets_sync.sync_to_sheet(item):
        db.mark_synced(item_id)
        item["synced"] = True
    else:
        item["synced"] = False
    return item


@app.get("/search")
def search(q: str = "", category: Optional[str] = None, limit: int = 100,
           key: Optional[str] = None,
           x_api_key: Optional[str] = Header(None)):
    _check_key(x_api_key, key)
    return {"results": db.search(q, category, limit),
            "categories": db.category_counts()}


@app.get("/items")
def items(limit: int = 100, key: Optional[str] = None,
          x_api_key: Optional[str] = Header(None)):
    _check_key(x_api_key, key)
    return {"results": db.recent(limit)}


@app.get("/image/{item_id}")
def image(item_id: int, key: Optional[str] = None,
          x_api_key: Optional[str] = Header(None)):
    _check_key(x_api_key, key)
    item = db.get_item(item_id)
    if not item or not os.path.exists(item["image_path"] or ""):
        raise HTTPException(404, "image not found")
    return FileResponse(item["image_path"])


@app.get("/", response_class=HTMLResponse)
def home():
    return HOME_HTML

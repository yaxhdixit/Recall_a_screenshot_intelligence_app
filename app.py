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

import os
import time

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import HTMLResponse

import db
import extractor
import sheets_sync

API_KEY = os.environ.get("INGEST_API_KEY", "")
IMAGE_DIR = os.path.join(os.path.dirname(__file__), "images")
os.makedirs(IMAGE_DIR, exist_ok=True)

app = FastAPI(title="Screenshot Memory")
db.init_db()


def _check_key(x_api_key: str | None) -> None:
    if API_KEY and x_api_key != API_KEY:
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
    x_api_key: str | None = Header(None),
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
def search(q: str = "", category: str | None = None, limit: int = 50,
           x_api_key: str | None = Header(None)):
    _check_key(x_api_key)
    return {"results": db.search(q, category, limit)}


@app.get("/items")
def items(limit: int = 50, x_api_key: str | None = Header(None)):
    _check_key(x_api_key)
    return {"results": db.recent(limit)}


@app.get("/", response_class=HTMLResponse)
def home():
    return """<!doctype html><meta charset=utf-8>
<title>Screenshot Memory</title>
<style>body{font-family:system-ui;max-width:720px;margin:40px auto;padding:0 16px}
input{width:100%;padding:12px;font-size:16px;border:1px solid #ccc;border-radius:10px}
.card{border:1px solid #e5e5e5;border-radius:12px;padding:12px 16px;margin:12px 0}
.tag{background:#eef;border-radius:20px;padding:2px 10px;font-size:12px;margin-right:6px}
small{color:#777}</style>
<h2>📸 Screenshot Memory</h2>
<input id=q placeholder="Search your screenshots… (e.g. train ticket, ₹, invoice)">
<div id=out></div>
<script>
const q=document.getElementById('q'),out=document.getElementById('out');
async function run(){const r=await fetch('/search?q='+encodeURIComponent(q.value));
const d=await r.json();out.innerHTML=d.results.map(i=>`<div class=card>
<b>${i.summary||'(no summary)'}</b><br><small>${i.captured_at||''} · ${i.category}</small><br>
${(i.tags||[]).map(t=>`<span class=tag>${t}</span>`).join('')}
<pre style="white-space:pre-wrap">${(i.full_text||'').slice(0,400)}</pre></div>`).join('')
||'<p>No matches.</p>';}
q.addEventListener('input',run);run();
</script>"""

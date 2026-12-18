"""Sync each record to Google Sheets — free, no Google Cloud project needed.

How it works: you deploy the tiny Apps Script in apps_script.gs as a web
app bound to your spreadsheet (2 minutes, steps in README). It gives you a
URL like https://script.google.com/macros/s/XXXX/exec. Put that URL in
SHEETS_WEBHOOK_URL and this module POSTs each record to it; the script
appends a row to the master tab and the matching category tab.

Apps Script + Sheets are free within Google's quotas, which a personal
screenshot stream will never hit.
"""
from __future__ import annotations

import os

import httpx


def sync_to_sheet(item: dict) -> bool:
    url = os.environ.get("SHEETS_WEBHOOK_URL")
    if not url:
        return False
    ent = item.get("entities") or {}
    payload = {
        "secret": os.environ.get("SHEETS_WEBHOOK_SECRET", ""),
        "captured_at": item.get("captured_at", ""),
        "category": item.get("category", ""),
        "summary": item.get("summary", ""),
        "amounts": ", ".join(ent.get("amounts", [])),
        "dates": ", ".join(ent.get("dates", [])),
        "links": ", ".join(ent.get("links", [])),
        "phones": ", ".join(ent.get("phones", [])),
        "emails": ", ".join(ent.get("emails", [])),
        "ids": ", ".join(ent.get("ids", [])),
        "tags": ", ".join(item.get("tags", [])),
        "action_items": "; ".join(item.get("action_items", [])),
        "full_text": item.get("full_text", "")[:4000],
        "source_app": item.get("source_app", ""),
    }
    try:
        r = httpx.post(url, json=payload, timeout=30, follow_redirects=True)
        return r.status_code == 200 and r.json().get("ok") is True
    except Exception:
        return False

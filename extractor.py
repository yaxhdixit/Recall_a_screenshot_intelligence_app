"""Screenshot -> structured record extraction.

Zero-cost by design. Three OCR/extraction providers, in priority order:

1. Gemini free tier   (only if GEMINI_API_KEY is set)  - best structure,
   but Google may use free-tier data to improve its products. Opt-in only.
2. Groq free tier     (only if GROQ_API_KEY is set)    - vision model,
   free rate-limited tier.
3. Tesseract + rules  (default, no key)                - 100% local,
   100% private, 100% free. Needs the `tesseract` binary on the host
   (apt install tesseract-ocr) or OCR text supplied by the phone
   (ML Kit on-device, also free) via the `ocr_text` field.

Whatever the provider, sensitive values (OTP, card numbers, passwords)
are redacted before anything is stored or synced.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field, asdict
from typing import Optional

import httpx

CATEGORIES = [
    "receipt", "ticket", "chat", "article", "product", "code_otp",
    "address", "job_post", "finance", "social", "meme", "other",
]

EXTRACTION_PROMPT = """You are extracting structured data from a phone screenshot.
Return ONLY valid JSON with exactly these keys:
{
  "category": one of %s,
  "summary": one-line summary of what this screenshot shows,
  "full_text": all readable text in the screenshot, verbatim,
  "entities": {
    "amounts": [], "dates": [], "links": [], "phones": [],
    "emails": [], "names": [], "ids": [], "places": []
  },
  "tags": [up to 5 short lowercase tags],
  "action_items": [anything the user may need to do, e.g. pay, reply, attend]
}
Do not invent values that are not visible.""" % json.dumps(CATEGORIES)


@dataclass
class Record:
    category: str = "other"
    summary: str = ""
    full_text: str = ""
    entities: dict = field(default_factory=lambda: {
        "amounts": [], "dates": [], "links": [], "phones": [],
        "emails": [], "names": [], "ids": [], "places": [],
    })
    tags: list = field(default_factory=list)
    action_items: list = field(default_factory=list)
    provider: str = "none"

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------- redaction
_OTP_RE = re.compile(r"\b(?:otp|code|pin|password|passwd)\b[^\d]{0,20}(\d{4,8})\b", re.I)
_CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_SECRET_LINE_RE = re.compile(r"(?i)(password|passwd|pin)\s*[:=]\s*\S+")


def redact(text: str) -> str:
    text = _OTP_RE.sub(lambda m: m.group(0).replace(m.group(1), "•" * len(m.group(1))), text)
    text = _CARD_RE.sub(lambda m: "•" * 12 + m.group(0)[-4:] if len(re.sub(r"\D", "", m.group(0))) >= 13 else m.group(0), text)
    text = _SECRET_LINE_RE.sub(r"\1: ••••••", text)
    return text


# ------------------------------------------------------------------- rules
_LINK_RE = re.compile(r"https?://[^\s)\]]+|www\.[^\s)\]]+")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_PHONE_RE = re.compile(r"(?:\+91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}\b")
_AMOUNT_RE = re.compile(r"(?:₹|Rs\.?|INR|\$)\s?[\d,]+(?:\.\d{1,2})?")
_DATE_RE = re.compile(
    r"\b\d{1,2}[-/ ](?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-/ ]\d{2,4}\b"
    r"|\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{2,4}\b", re.I)
_ID_RE = re.compile(r"\b(?:order|booking|pnr|txn|transaction|ref|id)[:\s#]*([A-Z0-9-]{5,})\b", re.I)

_CATEGORY_RULES = [
    ("code_otp", r"\botp\b|one[- ]time password|verification code"),
    ("ticket", r"\bpnr\b|boarding|flight|train|seat no|gate \d|e-?ticket|booking confirmed"),
    ("receipt", r"invoice|receipt|subtotal|gst|amount paid|payment successful|order placed"),
    ("finance", r"balance|bank|upi|debited|credited|statement|mutual fund|portfolio"),
    ("job_post", r"hiring|job description|apply now|experience required|ctc|walk-?in"),
    ("product", r"add to cart|buy now|mrp|discount|% off|free delivery"),
    ("address", r"\bpin ?code\b|\b\d{6}\b.*(?:road|street|nagar|sector)|delivery address"),
    ("chat", r"typing\.\.\.|last seen|online$|whatsapp|telegram"),
    ("social", r"likes|followers|retweet|repost|instagram|linkedin"),
    ("article", r"min read|published|author|newsletter|subscribe"),
]


def extract_with_rules(text: str) -> Record:
    rec = Record(full_text=text, provider="tesseract+rules")
    low = text.lower()
    for cat, pat in _CATEGORY_RULES:
        if re.search(pat, low, re.M):
            rec.category = cat
            break
    rec.entities["links"] = sorted(set(_LINK_RE.findall(text)))
    rec.entities["emails"] = sorted(set(_EMAIL_RE.findall(text)))
    rec.entities["phones"] = sorted(set(_PHONE_RE.findall(text)))
    rec.entities["amounts"] = sorted(set(_AMOUNT_RE.findall(text)))
    rec.entities["dates"] = sorted(set(_DATE_RE.findall(text)))
    rec.entities["ids"] = sorted(set(_ID_RE.findall(text)))
    # A 10-digit PNR/order id also matches the phone pattern; ids win.
    rec.entities["phones"] = [p for p in rec.entities["phones"]
                              if re.sub(r"\D", "", p)[-10:] not in rec.entities["ids"]]
    lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) > 3]
    rec.summary = (lines[0][:120] if lines else "")
    rec.tags = [rec.category]
    return rec


# --------------------------------------------------------------------- OCR
def ocr_tesseract(image_bytes: bytes) -> Optional[str]:
    if not shutil.which("tesseract"):
        return None
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        f.write(image_bytes)
        path = f.name
    try:
        out = subprocess.run(["tesseract", path, "stdout", "--psm", "6"],
                             capture_output=True, text=True, timeout=60)
        return out.stdout.strip() or None
    except Exception:
        return None
    finally:
        os.unlink(path)


def _parse_llm_json(raw: str, provider: str) -> Optional[Record]:
    m = re.search(r"\{.*\}", raw, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    rec = Record(provider=provider)
    rec.category = data.get("category") if data.get("category") in CATEGORIES else "other"
    rec.summary = str(data.get("summary", ""))[:200]
    rec.full_text = str(data.get("full_text", ""))
    ent = data.get("entities") or {}
    for k in rec.entities:
        v = ent.get(k) or []
        rec.entities[k] = [str(x) for x in v][:20]
    rec.tags = [str(t).lower() for t in (data.get("tags") or [])][:5]
    rec.action_items = [str(a) for a in (data.get("action_items") or [])][:10]
    return rec


def extract_gemini(image_bytes: bytes, mime: str) -> Optional[Record]:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    model = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    body = {"contents": [{"parts": [
        {"text": EXTRACTION_PROMPT},
        {"inline_data": {"mime_type": mime,
                         "data": base64.b64encode(image_bytes).decode()}},
    ]}]}
    try:
        r = httpx.post(url, json=body, timeout=60)
        r.raise_for_status()
        raw = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return _parse_llm_json(raw, "gemini-free")
    except Exception:
        return None


def extract_groq(image_bytes: bytes, mime: str) -> Optional[Record]:
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return None
    model = os.environ.get("GROQ_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
    b64 = base64.b64encode(image_bytes).decode()
    body = {"model": model, "messages": [{"role": "user", "content": [
        {"type": "text", "text": EXTRACTION_PROMPT},
        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
    ]}]}
    try:
        r = httpx.post("https://api.groq.com/openai/v1/chat/completions",
                       json=body, timeout=60,
                       headers={"Authorization": f"Bearer {key}"})
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]
        return _parse_llm_json(raw, "groq-free")
    except Exception:
        return None


def extract(image_bytes: bytes, mime: str = "image/png",
            ocr_text: Optional[str] = None) -> Record:
    """Main entry. ocr_text = text already extracted on the phone (ML Kit)."""
    rec = extract_gemini(image_bytes, mime) or extract_groq(image_bytes, mime)
    if rec is None:
        text = ocr_text or ocr_tesseract(image_bytes) or ""
        rec = extract_with_rules(text)
        if ocr_text:
            rec.provider = "mlkit+rules"
    # Merge regex entities the LLM may have missed, then redact everything.
    if rec.full_text:
        rules = extract_with_rules(rec.full_text)
        for k, vals in rules.entities.items():
            rec.entities[k] = sorted(set(rec.entities[k]) | set(vals))
    rec.full_text = redact(rec.full_text)
    rec.summary = redact(rec.summary)
    return rec

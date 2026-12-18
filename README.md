# Screenshot Memory

Take a screenshot on your OnePlus 10 Pro → it is OCR'd, categorised,
searchable, and appears as a row in your Google Sheet. Automatically.

**Hard rule: ₹0 / $0 everywhere.** Every component below is free,
on-device, or self-hosted. No paid API, no paid hosting, no paid app.

## The zero-cost stack

| Piece | Choice | Cost |
|---|---|---|
| Screenshot detection | Native Android app we build (MediaStore observer) or MacroDroid free | ₹0 |
| OCR | ML Kit on-device (in the app) or Tesseract on the backend | ₹0 |
| Categorisation + entities | Rule engine in `extractor.py` | ₹0 |
| Smarter extraction (optional) | Gemini / Groq **free tier** key | ₹0 (see privacy note) |
| Database + search | SQLite + FTS5 in this repo | ₹0 |
| Google Sheets sync | Apps Script webhook (`apps_script.gs`) | ₹0 |
| Hosting | Your PC + Tailscale, or Oracle Cloud Always Free VM | ₹0 |

### Privacy note on free-tier LLMs
Gemini's free tier may use your data to improve Google's products, and
screenshots contain OTPs, balances, chats. Default setup therefore uses
**no cloud LLM at all** — on-device OCR + local rules. OTPs, card numbers
and passwords are redacted before storage either way. Add a free-tier key
only if you accept that trade-off for better structure.

## How it flows

```
OnePlus screenshot
  -> app/MacroDroid detects new file in Pictures/Screenshots
  -> POST /ingest (image + timestamp)          [this backend]
  -> OCR (ML Kit text sent along, or Tesseract)
  -> category + entities + summary + redaction [extractor.py]
  -> SQLite + full-text index                  [db.py]
  -> row appended to Google Sheet              [sheets_sync.py -> Apps Script]
Search: web page at /  ·  GET /search?q=...  ·  filter inside Sheets
```

## Run the backend

```bash
cd screenshot-memory
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # set INGEST_API_KEY to any random string
.venv/bin/uvicorn app:app --host 0.0.0.0 --port 8000
```

Optional local OCR on the backend host: `sudo apt install tesseract-ocr`
(not needed if the phone sends ML Kit text).

### Make it reachable from the phone (free options)
1. **Home PC + Tailscale (recommended):** install Tailscale (free personal
   plan) on PC and phone; phone posts to `http://<pc-name>:8000`. Private,
   no port forwarding.
2. **Oracle Cloud Always Free VM:** a genuinely free forever ARM VM;
   run the backend there behind HTTPS (Caddy + free Let's Encrypt cert).
3. **Cloudflare Tunnel** from your PC: free, gives a public HTTPS URL.

## Google Sheets setup (2 minutes, free)

1. Create a sheet named **Screenshot Memory**.
2. Extensions → Apps Script → paste `apps_script.gs`, set `SECRET`.
3. Deploy → Web app → Execute as **Me**, access **Anyone** → copy URL.
4. In `.env`: `SHEETS_WEBHOOK_URL=<url>`, `SHEETS_WEBHOOK_SECRET=<SECRET>`.

Rows land in the **All** tab plus a tab per category (receipt, ticket, …).

## Phone trigger — two free routes

### Route A: MacroDroid (working today, no code)
MacroDroid's free version is enough for one macro:
- Trigger: **File Created** in `/storage/emulated/0/Pictures/Screenshots`
  (OnePlus saves screenshots there; check DCIM/Screenshots if empty).
- Action: **HTTP Request** → POST multipart to
  `http://<backend>:8000/ingest`, file field name `image`,
  header `X-API-Key: <your key>`, form fields `captured_at`, `source_app`.
- Also whitelist MacroDroid in OxygenOS battery settings
  (Settings → Battery → Battery optimization → Don't optimize), or
  OxygenOS will kill it in the background.

### Route B: Native app (the real product)
Kotlin app, sideloaded APK (free, no Play Store needed for personal use):
- `ContentObserver` on `MediaStore.Images` filtered to the Screenshots
  bucket → fires within a second of capture.
- ML Kit Text Recognition on-device (free, offline) → sends image +
  `ocr_text`, so the backend needs no OCR at all.
- WorkManager upload queue (retries on Wi-Fi, survives reboots).
- In-app search screen hitting `/search`.
- Same OxygenOS battery whitelist step on first launch.

## Roadmap
- [x] Backend: ingest → extract → store → search → Sheets sync
- [x] Native Kotlin app with ML Kit (`android-app/`, APK via free GitHub Actions)
- [ ] First live run on the OnePlus (install APK, connect backend + Sheet)
- [ ] Semantic search (local MiniLM embeddings — free, runs on backend)
- [ ] Duplicate detection (perceptual hash) + auto-delete processed shots
- [ ] Weekly Gmail digest (free via Apps Script MailApp)

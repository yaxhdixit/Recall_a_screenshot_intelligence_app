# Screenshot Memory — Android app

Native Kotlin app for the OnePlus 10 Pro. Watches for new screenshots,
OCRs them on-device with ML Kit (free, offline), and uploads to your
backend, which categorises them and appends rows to your Google Sheet.

## Get the APK — two free routes

### Route 1: GitHub Actions (no installs on your PC)
1. Create a GitHub repo (e.g. `screenshot-memory`) and push the whole
   `screenshot-memory` folder to it — the workflow is already at
   `.github/workflows/build-apk.yml` in the folder root.
2. GitHub → Actions tab → wait ~3 minutes → open the run →
   download the `screenshot-memory-apk` artifact → unzip → `app-debug.apk`.
3. Copy the APK to your phone and install it (allow "install unknown
   apps" for your file manager when Android asks).

### Route 2: Android Studio (free)
Open this `android-app` folder in Android Studio, let it sync, then
Run ▶ with your phone connected by USB (USB debugging on), or
Build → Build APK(s).

## First-run setup on the phone
1. Open **Screenshot Memory**.
2. Backend URL: where your backend runs, e.g.
   `http://192.168.1.10:8000` (same Wi-Fi) or your Tailscale name.
3. API key: same value as `INGEST_API_KEY` in the backend `.env`.
4. **Save settings → Test connection** (should say ✓ reachable).
5. **Allow background running** — critical on OnePlus/OxygenOS,
   which otherwise kills the watcher within the hour.
6. **Turn ON screenshot capture** → grant photo + notification access.
7. Take any screenshot. Within seconds it should appear in your
   Google Sheet and on the backend search page.

## How it works
- `ScreenshotService` — foreground service with a MediaStore
  `ContentObserver`; fires ~1.5s after a screenshot lands in any
  `Screenshots` folder. Existing screenshots are baselined on first
  run, so your history is not uploaded.
- `UploadWorker` — WorkManager job per screenshot: ML Kit OCR
  on-device, then multipart POST to `/ingest`. Retries with backoff
  until the backend accepts it (works offline, uploads later).
- `BootReceiver` — restarts capture after a reboot if it was on.

## Notes
- Debug APK is fine for personal use forever; no Play Store, no fees.
- The persistent notification is required by Android for foreground
  services — it is also your proof capture is alive.
- If uploads stop: check battery whitelist first, then backend URL.

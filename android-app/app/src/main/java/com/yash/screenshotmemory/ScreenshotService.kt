package com.yash.screenshotmemory

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.ContentUris
import android.content.Intent
import android.database.ContentObserver
import android.net.Uri
import android.os.Handler
import android.os.IBinder
import android.os.Build
import android.os.Looper
import android.content.pm.ServiceInfo
import android.provider.MediaStore
import androidx.core.app.NotificationCompat
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.NetworkType
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.workDataOf
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.concurrent.TimeUnit

/**
 * Foreground service that watches MediaStore for new screenshots.
 * OnePlus/OxygenOS saves them under Pictures/Screenshots (some builds
 * DCIM/Screenshots) — we match any path containing "Screenshots".
 */
class ScreenshotService : Service() {

    private var observer: ContentObserver? = null
    private val handler = Handler(Looper.getMainLooper())
    private var scanScheduled = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        // Android 14+ requires the foreground-service type at start time too.
        if (Build.VERSION.SDK_INT >= 34) {
            startForeground(
                NOTIF_ID, buildNotification(),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC
            )
        } else {
            startForeground(NOTIF_ID, buildNotification())
        }
        // Baseline: ignore everything that already exists on first run,
        // so enabling the service doesn't upload your whole history.
        if (Prefs.lastProcessedId(this) < 0) {
            Prefs.setLastProcessedId(this, latestScreenshotId())
        }
        val obs = object : ContentObserver(handler) {
            override fun onChange(selfChange: Boolean, uri: Uri?) {
                scheduleScan()
            }
        }
        observer = obs
        contentResolver.registerContentObserver(
            MediaStore.Images.Media.EXTERNAL_CONTENT_URI, true, obs
        )
        Prefs.setLastEvent(this, "Capture service started")
        scanForNewScreenshots()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        scanForNewScreenshots()
        return START_STICKY
    }

    override fun onDestroy() {
        observer?.let { contentResolver.unregisterContentObserver(it) }
        super.onDestroy()
    }

    /** Debounce: a screenshot write triggers several MediaStore changes. */
    private fun scheduleScan() {
        if (scanScheduled) return
        scanScheduled = true
        handler.postDelayed({
            scanScheduled = false
            scanForNewScreenshots()
        }, 1500)
    }

    private fun latestScreenshotId(): Long {
        // Newest first: baselining to the oldest id would upload history.
        queryScreenshots(afterId = -1, limit = 1, newestFirst = true)
            .firstOrNull()?.let { return it.first }
        return 0L
    }

    /** Returns list of (id, dateAddedSeconds) for screenshots after [afterId]. */
    private fun queryScreenshots(afterId: Long, limit: Int = 50, newestFirst: Boolean = false): List<Pair<Long, Long>> {
        val results = mutableListOf<Pair<Long, Long>>()
        val projection = arrayOf(
            MediaStore.Images.Media._ID,
            MediaStore.Images.Media.DATE_ADDED
        )
        // Match by folder OR filename, any case: OxygenOS variants save to
        // Pictures/Screenshots, DCIM/Screenshots, or name files Screenshot_*.
        val selection =
            "(${MediaStore.Images.Media.RELATIVE_PATH} LIKE ? OR " +
            "${MediaStore.Images.Media.DISPLAY_NAME} LIKE ?) AND " +
            "${MediaStore.Images.Media._ID} > ?"
        val args = arrayOf("%screenshot%", "%screenshot%", afterId.toString())
        try {
            contentResolver.query(
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                projection, selection, args,
                if (newestFirst) "${MediaStore.Images.Media._ID} DESC" else "${MediaStore.Images.Media._ID} ASC"
            )?.use { cursor ->
                val idCol = cursor.getColumnIndexOrThrow(MediaStore.Images.Media._ID)
                val dateCol = cursor.getColumnIndexOrThrow(MediaStore.Images.Media.DATE_ADDED)
                while (cursor.moveToNext() && results.size < limit) {
                    results.add(cursor.getLong(idCol) to cursor.getLong(dateCol))
                }
            }
        } catch (e: SecurityException) {
            Prefs.setLastEvent(this, "No photo permission — grant 'Allow all' in Settings > Apps > Recall > Permissions")
        }
        return results
    }

    private fun scanForNewScreenshots() {
        val lastId = Prefs.lastProcessedId(this)
        val fresh = queryScreenshots(afterId = lastId)
        if (fresh.isEmpty()) {
            Prefs.setLastEvent(this, "Scan ran, 0 new screenshots (baseline id $lastId)")
            return
        }
        Prefs.setLastEvent(this, "Detected ${fresh.size} new screenshot(s), uploading…")
        val fmt = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)
        for ((id, dateAdded) in fresh) {
            val uri = ContentUris.withAppendedId(
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI, id
            )
            val request = OneTimeWorkRequestBuilder<UploadWorker>()
                .setInputData(
                    workDataOf(
                        UploadWorker.KEY_URI to uri.toString(),
                        UploadWorker.KEY_CAPTURED_AT to fmt.format(Date(dateAdded * 1000))
                    )
                )
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .build()
            WorkManager.getInstance(this).enqueueUniqueWork(
                    "upload-$id", ExistingWorkPolicy.KEEP, request
                )
        }
        Prefs.setLastProcessedId(this, fresh.maxOf { it.first })
    }

    private fun buildNotification(): Notification {
        val channelId = "screenshot_memory"
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(
                channelId, "Recall",
                NotificationManager.IMPORTANCE_LOW
            )
        )
        return NotificationCompat.Builder(this, channelId)
            .setContentTitle("Recall is on")
            .setContentText("New screenshots will be saved to your sheet")
            .setSmallIcon(android.R.drawable.ic_menu_camera)
            .setOngoing(true)
            .build()
    }

    companion object {
        private const val NOTIF_ID = 1001
    }
}

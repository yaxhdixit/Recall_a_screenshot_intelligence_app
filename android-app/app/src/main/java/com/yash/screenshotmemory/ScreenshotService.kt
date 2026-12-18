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
import android.os.Looper
import android.provider.MediaStore
import androidx.core.app.NotificationCompat
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.NetworkType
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
        startForeground(NOTIF_ID, buildNotification())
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
        queryScreenshots(afterId = -1, limit = 1).firstOrNull()?.let { return it.first }
        return 0L
    }

    /** Returns list of (id, dateAddedSeconds) for screenshots after [afterId]. */
    private fun queryScreenshots(afterId: Long, limit: Int = 50): List<Pair<Long, Long>> {
        val results = mutableListOf<Pair<Long, Long>>()
        val projection = arrayOf(
            MediaStore.Images.Media._ID,
            MediaStore.Images.Media.DATE_ADDED
        )
        val selection =
            "${MediaStore.Images.Media.RELATIVE_PATH} LIKE ? AND ${MediaStore.Images.Media._ID} > ?"
        val args = arrayOf("%Screenshots%", afterId.toString())
        try {
            contentResolver.query(
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI,
                projection, selection, args,
                "${MediaStore.Images.Media._ID} ASC"
            )?.use { cursor ->
                val idCol = cursor.getColumnIndexOrThrow(MediaStore.Images.Media._ID)
                val dateCol = cursor.getColumnIndexOrThrow(MediaStore.Images.Media.DATE_ADDED)
                while (cursor.moveToNext() && results.size < limit) {
                    results.add(cursor.getLong(idCol) to cursor.getLong(dateCol))
                }
            }
        } catch (e: SecurityException) {
            // READ_MEDIA_IMAGES not granted yet; MainActivity asks for it.
        }
        return results
    }

    private fun scanForNewScreenshots() {
        val lastId = Prefs.lastProcessedId(this)
        val fresh = queryScreenshots(afterId = lastId)
        if (fresh.isEmpty()) return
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
            WorkManager.getInstance(this).enqueue(request)
        }
        Prefs.setLastProcessedId(this, fresh.maxOf { it.first })
    }

    private fun buildNotification(): Notification {
        val channelId = "screenshot_memory"
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(
                channelId, "Screenshot Memory",
                NotificationManager.IMPORTANCE_LOW
            )
        )
        return NotificationCompat.Builder(this, channelId)
            .setContentTitle("Screenshot Memory is on")
            .setContentText("New screenshots will be saved to your sheet")
            .setSmallIcon(android.R.drawable.ic_menu_camera)
            .setOngoing(true)
            .build()
    }

    companion object {
        private const val NOTIF_ID = 1001
    }
}

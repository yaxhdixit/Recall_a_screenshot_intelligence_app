package com.yash.screenshotmemory

import android.content.Context
import android.net.Uri
import androidx.work.Worker
import androidx.work.WorkerParameters
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.util.concurrent.TimeUnit

/**
 * Uploads one screenshot: ML Kit OCR on-device (free, offline),
 * then multipart POST to the backend /ingest endpoint.
 * WorkManager retries with backoff until it succeeds.
 */
class UploadWorker(ctx: Context, params: WorkerParameters) : Worker(ctx, params) {

    override fun doWork(): Result {
        val uriString = inputData.getString(KEY_URI) ?: return Result.failure()
        val capturedAt = inputData.getString(KEY_CAPTURED_AT) ?: ""
        val backend = Prefs.backendUrl(applicationContext)
        if (backend.isEmpty()) return Result.retry()

        val uri = Uri.parse(uriString)
        val bytes = try {
            applicationContext.contentResolver.openInputStream(uri)?.use { it.readBytes() }
        } catch (e: Exception) {
            null
        } ?: return Result.failure() // image deleted before upload; drop it

        val ocrText = recognizeText(uri)

        val body = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart(
                "image", "screenshot.png",
                bytes.toRequestBody("image/png".toMediaType())
            )
            .addFormDataPart("captured_at", capturedAt)
            .addFormDataPart("source_app", "")
            .addFormDataPart("ocr_text", ocrText)
            .build()

        val request = Request.Builder()
            .url("$backend/ingest")
            .header("X-API-Key", Prefs.apiKey(applicationContext))
            .post(body)
            .build()

        return try {
            client.newCall(request).execute().use { response ->
                when {
                    response.isSuccessful -> Result.success()
                    response.code in 400..499 -> Result.failure() // bad key/config
                    else -> Result.retry()
                }
            }
        } catch (e: Exception) {
            Result.retry() // network down; WorkManager will try again
        }
    }

    private fun recognizeText(uri: Uri): String {
        return try {
            val image = InputImage.fromFilePath(applicationContext, uri)
            val recognizer = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
            val result = Tasks.await(recognizer.process(image), 30, TimeUnit.SECONDS)
            result.text
        } catch (e: Exception) {
            "" // backend falls back to its own OCR / rules
        }
    }

    companion object {
        const val KEY_URI = "uri"
        const val KEY_CAPTURED_AT = "captured_at"
        private val client = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .writeTimeout(60, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .build()
    }
}

package com.yash.screenshotmemory

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.PowerManager
import android.provider.Settings
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import android.widget.Toast
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import okhttp3.OkHttpClient
import okhttp3.Request
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

class MainActivity : AppCompatActivity() {

    private lateinit var backendUrlInput: EditText
    private lateinit var apiKeyInput: EditText
    private lateinit var toggleButton: Button
    private lateinit var statusText: TextView
    private val io = Executors.newSingleThreadExecutor()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        backendUrlInput = findViewById(R.id.backendUrl)
        apiKeyInput = findViewById(R.id.apiKey)
        toggleButton = findViewById(R.id.toggleButton)
        statusText = findViewById(R.id.statusText)

        backendUrlInput.setText(Prefs.backendUrl(this))
        apiKeyInput.setText(Prefs.apiKey(this))
        refreshUi()

        findViewById<Button>(R.id.saveButton).setOnClickListener {
            Prefs.setBackendUrl(this, backendUrlInput.text.toString())
            Prefs.setApiKey(this, apiKeyInput.text.toString())
            toast("Saved")
            refreshUi()
        }

        toggleButton.setOnClickListener {
            if (Prefs.enabled(this)) {
                Prefs.setEnabled(this, false)
                stopService(Intent(this, ScreenshotService::class.java))
                toast("Capture OFF")
            } else {
                if (!ensurePermissions()) return@setOnClickListener
                Prefs.setBackendUrl(this, backendUrlInput.text.toString())
                Prefs.setApiKey(this, apiKeyInput.text.toString())
                if (Prefs.backendUrl(this).isEmpty()) {
                    toast("Enter your backend URL first")
                    return@setOnClickListener
                }
                Prefs.setEnabled(this, true)
                ContextCompat.startForegroundService(
                    this, Intent(this, ScreenshotService::class.java)
                )
                toast("Capture ON — take a screenshot to test")
            }
            refreshUi()
        }

        findViewById<Button>(R.id.testButton).setOnClickListener { testConnection() }
        findViewById<Button>(R.id.batteryButton).setOnClickListener { requestBatteryWhitelist() }
        findViewById<Button>(R.id.searchButton).setOnClickListener {
            val url = Prefs.backendUrl(this)
            if (url.isEmpty()) toast("Save your backend URL first")
            else startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        }
    }

    private fun refreshUi() {
        val on = Prefs.enabled(this)
        toggleButton.text = if (on) "Turn OFF screenshot capture"
                            else "Turn ON screenshot capture"
        statusText.text = buildString {
            append(if (on) "● Capture is ON\n" else "○ Capture is OFF\n")
            append("Backend: ${Prefs.backendUrl(this@MainActivity).ifEmpty { "(not set)" }}\n")
            append("Take any screenshot — within seconds it should appear ")
            append("in your Google Sheet and on the search page.")
        }
    }

    private fun ensurePermissions(): Boolean {
        val needed = mutableListOf(Manifest.permission.READ_MEDIA_IMAGES)
        if (Build.VERSION.SDK_INT >= 33) needed.add(Manifest.permission.POST_NOTIFICATIONS)
        val missing = needed.filter {
            ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
        }
        if (missing.isNotEmpty()) {
            ActivityCompat.requestPermissions(this, missing.toTypedArray(), 100)
            toast("Grant photo access, then tap Turn ON again")
            return false
        }
        return true
    }

    private fun requestBatteryWhitelist() {
        val pm = getSystemService(PowerManager::class.java)
        if (pm.isIgnoringBatteryOptimizations(packageName)) {
            toast("Already allowed to run in background ✓")
            return
        }
        // OxygenOS kills background apps aggressively; this exemption is
        // the difference between "works" and "stops after an hour".
        val intent = Intent(
            Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS,
            Uri.parse("package:$packageName")
        )
        try {
            startActivity(intent)
        } catch (e: Exception) {
            startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        }
    }

    private fun testConnection() {
        val url = backendUrlInput.text.toString().trim().trimEnd('/')
        if (url.isEmpty()) {
            toast("Enter your backend URL first")
            return
        }
        statusText.text = "Testing $url …"
        io.execute {
            val result = try {
                val client = OkHttpClient.Builder()
                    .connectTimeout(10, TimeUnit.SECONDS).build()
                client.newCall(Request.Builder().url("$url/health").build())
                    .execute().use { resp ->
                        if (resp.isSuccessful) "✓ Backend reachable"
                        else "Backend replied HTTP ${resp.code}"
                    }
            } catch (e: Exception) {
                "✗ Cannot reach backend: ${e.message}\n" +
                    "Check the PC is on, backend running, same Wi-Fi / Tailscale up."
            }
            runOnUiThread { statusText.text = result }
        }
    }

    private fun toast(msg: String) =
        Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
}

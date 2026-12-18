package com.yash.screenshotmemory

import android.content.Context
import android.content.SharedPreferences

object Prefs {
    private fun prefs(ctx: Context): SharedPreferences =
        ctx.getSharedPreferences("screenshot_memory", Context.MODE_PRIVATE)

    fun backendUrl(ctx: Context): String =
        prefs(ctx).getString("backend_url", "") ?: ""

    fun setBackendUrl(ctx: Context, v: String) =
        prefs(ctx).edit().putString("backend_url", v.trim().trimEnd('/')).apply()

    fun apiKey(ctx: Context): String =
        prefs(ctx).getString("api_key", "") ?: ""

    fun setApiKey(ctx: Context, v: String) =
        prefs(ctx).edit().putString("api_key", v.trim()).apply()

    fun enabled(ctx: Context): Boolean =
        prefs(ctx).getBoolean("enabled", false)

    fun setEnabled(ctx: Context, v: Boolean) =
        prefs(ctx).edit().putBoolean("enabled", v).apply()

    /** Highest MediaStore image id already handed to the uploader. */
    fun lastProcessedId(ctx: Context): Long =
        prefs(ctx).getLong("last_id", -1L)

    fun setLastProcessedId(ctx: Context, v: Long) =
        prefs(ctx).edit().putLong("last_id", v).apply()
}

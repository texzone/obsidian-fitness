package com.obsidianfit.app.domain

import android.os.SystemClock
import kotlin.math.ceil

data class RestTimerSnapshot(
    val remainingSeconds: Int = 0,
    val totalSeconds: Int = 0,
    val endElapsedRealtimeMs: Long = 0L,
    val isActive: Boolean = false,
)

/**
 * Wall-clock rest timer backed by `SystemClock.elapsedRealtime()` so Android Doze,
 * backgrounding, or screen lock never cause countdown drift or stalls.
 */
class WallClockRestTimer(
    private val clockElapsedRealtimeMs: () -> Long = { SystemClock.elapsedRealtime() },
) {
    private var endElapsedRealtimeMs: Long = 0L
    private var totalSeconds: Int = 0
    private var finishedNotified: Boolean = true

    fun start(durationSeconds: Int): RestTimerSnapshot {
        val clamped = durationSeconds.coerceAtLeast(1)
        totalSeconds = clamped
        endElapsedRealtimeMs = clockElapsedRealtimeMs() + clamped * 1_000L
        finishedNotified = false
        return snapshot()
    }

    fun addSeconds(deltaSeconds: Int): RestTimerSnapshot {
        val now = clockElapsedRealtimeMs()
        val currentRemainingMs = (endElapsedRealtimeMs - now).coerceAtLeast(0L)
        val newRemainingMs = currentRemainingMs + deltaSeconds * 1_000L
        endElapsedRealtimeMs = now + newRemainingMs
        val newRemainingSec = ceil(newRemainingMs / 1_000.0).toInt().coerceAtLeast(1)
        totalSeconds = maxOf(totalSeconds, newRemainingSec)
        finishedNotified = false
        return snapshot()
    }

    fun skip(): RestTimerSnapshot {
        endElapsedRealtimeMs = 0L
        totalSeconds = 0
        finishedNotified = true
        return RestTimerSnapshot()
    }

    fun snapshot(): RestTimerSnapshot {
        if (endElapsedRealtimeMs <= 0L) return RestTimerSnapshot()
        val remainingMs = (endElapsedRealtimeMs - clockElapsedRealtimeMs()).coerceAtLeast(0L)
        val remainingSec = ceil(remainingMs / 1_000.0).toInt().coerceAtLeast(0)
        return if (remainingSec > 0) {
            RestTimerSnapshot(
                remainingSeconds = remainingSec,
                totalSeconds = totalSeconds.coerceAtLeast(remainingSec),
                endElapsedRealtimeMs = endElapsedRealtimeMs,
                isActive = true,
            )
        } else {
            RestTimerSnapshot(
                remainingSeconds = 0,
                totalSeconds = 0,
                endElapsedRealtimeMs = 0L,
                isActive = false,
            )
        }
    }

    /**
     * Returns true exactly once when the wall clock crosses or passes `endElapsedRealtimeMs`.
     */
    fun consumeJustFinished(): Boolean {
        if (finishedNotified || endElapsedRealtimeMs <= 0L) return false
        if (clockElapsedRealtimeMs() >= endElapsedRealtimeMs) {
            finishedNotified = true
            endElapsedRealtimeMs = 0L
            totalSeconds = 0
            return true
        }
        return false
    }
}

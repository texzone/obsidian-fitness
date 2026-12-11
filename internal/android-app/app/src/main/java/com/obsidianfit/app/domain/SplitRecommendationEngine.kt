package com.obsidianfit.app.domain

import com.obsidianfit.app.data.local.WorkoutSessionEntity
import com.obsidianfit.app.data.local.WorkoutSetLogEntity
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.MuscleRecoveryStatus
import com.obsidianfit.app.data.model.RecoveryState
import com.obsidianfit.app.data.model.WeeklyCadence
import com.obsidianfit.app.data.model.WorkoutSplit

class SplitRecommendationEngine {
    companion object {
        private const val HOURS_FATIGUED = 48L
        private const val HOURS_RECOVERING = 72L
        private const val MILLIS_PER_HOUR = 3_600_000L
    }

    fun computeRecoveryStatuses(
        muscleGroups: List<MuscleGroupInfo>,
        completedSessions: List<WorkoutSessionEntity>,
        nowMillis: Long,
        setLogs: List<WorkoutSetLogEntity> = emptyList(),
    ): List<MuscleRecoveryStatus> {
        val lastTrainedByGroup = mutableMapOf<String, Long>()
        fun recordGroup(groupId: String, timestamp: Long) {
            if (groupId.isBlank()) return
            val prev = lastTrainedByGroup[groupId]
            if (prev == null || timestamp > prev) {
                lastTrainedByGroup[groupId] = timestamp
            }
        }
        for (session in completedSessions) {
            val completedAt = session.completedAtMillis ?: continue
            recordGroup(session.group1Id, completedAt)
            recordGroup(session.group2Id, completedAt)
        }
        for (log in setLogs) {
            recordGroup(log.muscleGroupId, log.completedAtMillis)
        }

        return muscleGroups.map { group ->
            val lastMillis = lastTrainedByGroup[group.id]
            val hoursAgo = lastMillis?.let { ((nowMillis - it).coerceAtLeast(0L)) / MILLIS_PER_HOUR }
            val state = when {
                hoursAgo == null -> RecoveryState.FRESH
                hoursAgo < HOURS_FATIGUED -> RecoveryState.FATIGUED
                hoursAgo < HOURS_RECOVERING -> RecoveryState.RECOVERING
                else -> RecoveryState.FRESH
            }
            MuscleRecoveryStatus(
                muscleGroup = group,
                lastTrainedAtMillis = lastMillis,
                hoursSinceLastTrained = hoursAgo,
                state = state,
            )
        }
    }

    fun recommendSplit(
        splits: List<WorkoutSplit>,
        recoveryStatuses: List<MuscleRecoveryStatus>,
        completedSessions: List<WorkoutSessionEntity>,
        cadence: WeeklyCadence,
    ): WorkoutSplit? {
        if (splits.isEmpty()) return null
        val recoveryByGroup = recoveryStatuses.associateBy { it.muscleGroup.id }

        // For 3-day rolling cadence, strongly favor the next split in A -> B -> C -> D rotation
        // if its muscles are not fatigued (< 48h).
        if (cadence == WeeklyCadence.THREE_DAY_ROLLING && completedSessions.isNotEmpty()) {
            val lastSession = completedSessions.maxByOrNull { it.completedAtMillis ?: 0L }
            if (lastSession != null) {
                val lastIdx = splits.indexOfFirst {
                    it.block1GroupId == lastSession.group1Id && it.block2GroupId == lastSession.group2Id
                }
                if (lastIdx >= 0) {
                    val nextSplit = splits[(lastIdx + 1) % splits.size]
                    val g1Fresh = recoveryByGroup[nextSplit.block1GroupId]?.state != RecoveryState.FATIGUED
                    val g2Fresh = recoveryByGroup[nextSplit.block2GroupId]?.state != RecoveryState.FATIGUED
                    if (g1Fresh && g2Fresh) return nextSplit
                }
            }
        }

        fun groupScore(groupId: String): Double {
            val status = recoveryByGroup[groupId] ?: return 100.0
            val hours = status.hoursSinceLastTrained ?: return 140.0
            return when {
                hours < HOURS_FATIGUED -> -100.0 + hours
                hours < HOURS_RECOVERING -> -20.0 + (hours - HOURS_FATIGUED)
                else -> (hours / 24.0).coerceAtMost(14.0) * 10.0
            }
        }

        return splits.maxByOrNull { split ->
            val s1 = groupScore(split.block1GroupId)
            val s2 = groupScore(split.block2GroupId)
            minOf(s1, s2) + 0.5 * ((s1 + s2) / 2.0) - (split.dayNumber * 0.01)
        }
    }
}

package com.obsidianfit.app.data.local

import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey

@Entity(tableName = "muscle_groups")
data class MuscleGroupEntity(
    @PrimaryKey val id: String,
    val name: String,
    val shortDescription: String,
    val recommendedExercisesPerSession: Int,
    val anatomyZonesJson: String,
    val sortOrder: Int,
)

@Entity(tableName = "splits")
data class SplitEntity(
    @PrimaryKey val id: String,
    val dayNumber: Int,
    val name: String,
    val shortLabel: String,
    val block1GroupId: String,
    val block1Count: Int,
    val block2GroupId: String,
    val block2Count: Int,
    val rationale: String,
    val estimatedMinutes: Int,
)

@Entity(
    tableName = "exercises",
    indices = [Index(value = ["muscleGroupId"])]
)
data class ExerciseEntity(
    @PrimaryKey val id: String,
    val revision: Int,
    val name: String,
    val muscleGroupId: String,
    val secondaryMusclesJson: String,
    val equipment: String,
    val difficulty: String,
    val defaultSets: Int,
    val repRange: String,
    val restSeconds: Int,
    val shortBlurb: String,
    val formStepsJson: String,
    val viewAngle: String,
    val primaryAnatomyZonesJson: String,
    val secondaryAnatomyZonesJson: String,
    val videoUrl: String,
    val videoTitle: String,
    val videoChannel: String,
    val mediaSha256: String,
    val deprecated: Boolean,
    val targetMuscle: String = "",
    val mechanic: String = "",
    val searchAliasesJson: String = "[]",
)

/**
 * Stored strictly separately from `exercises` so catalog syncs NEVER overwrite Ali's preferences.
 */
@Entity(tableName = "exercise_preferences")
data class ExercisePreferenceEntity(
    @PrimaryKey val exerciseId: String,
    val preference: String,
    val updatedAtMillis: Long,
)

@Entity(tableName = "workout_sessions")
data class WorkoutSessionEntity(
    @PrimaryKey val sessionId: String,
    val splitName: String,
    val group1Id: String,
    val group2Id: String,
    val group1TargetCount: Int,
    val group2TargetCount: Int,
    val startedAtMillis: Long,
    val completedAtMillis: Long?,
    val status: String,
    val durationMinutes: Int = 0,
)

@Entity(
    tableName = "workout_set_logs",
    foreignKeys = [
        ForeignKey(
            entity = WorkoutSessionEntity::class,
            parentColumns = ["sessionId"],
            childColumns = ["sessionId"],
            onDelete = ForeignKey.CASCADE
        )
    ],
    indices = [
        Index(value = ["sessionId"]),
        Index(value = ["exerciseId", "completedAtMillis"]),
        Index(value = ["muscleGroupId", "completedAtMillis"]),
    ]
)
data class WorkoutSetLogEntity(
    @PrimaryKey(autoGenerate = true) val logId: Long = 0L,
    val sessionId: String,
    val exerciseId: String,
    val muscleGroupId: String,
    val exerciseOrder: Int,
    val setNumber: Int,
    val weight: Double,
    val reps: Int,
    val completedAtMillis: Long,
    val effortFeel: String? = null,
)

/**
 * Single-row crash-safe active workout draft snapshot persisted to Room whenever sets
 * are logged or exercises advance.
 */
@Entity(tableName = "active_session_draft")
data class ActiveSessionDraftEntity(
    @PrimaryKey val id: Int = 1,
    val payloadJson: String,
    val updatedAtMillis: Long,
)

package com.obsidianfit.app.data.model

import kotlinx.serialization.Serializable

@Serializable
data class SeedCatalogDto(
    val version: String = "1.0.0",
    val curatedFor: String = "Ali",
    val targetEnvironment: String = "full-commercial-gym",
    val generatedAt: String = "",
    val muscleGroups: List<MuscleGroupDto> = emptyList(),
    val splits: List<SplitDto> = emptyList(),
    val exercises: List<ExerciseDto> = emptyList(),
)

@Serializable
data class MuscleGroupDto(
    val id: String,
    val name: String,
    val shortDescription: String = "",
    val recommendedExercisesPerSession: Int = 3,
    val anatomyZones: List<String> = emptyList(),
)

@Serializable
data class SplitDto(
    val id: String,
    val dayNumber: Int = 1,
    val name: String,
    val shortLabel: String = "",
    val muscleGroups: List<String> = emptyList(),
    val rationale: String = "",
    val sessionStructure: SessionStructureDto? = null,
    val estimatedMinutes: Int = 45,
)

@Serializable
data class SessionStructureDto(
    val block1: SessionBlockDto,
    val block2: SessionBlockDto,
)

@Serializable
data class SessionBlockDto(
    val muscleGroup: String,
    val recommendedCount: Int = 3,
    val rule: String = "",
)

@Serializable
data class ExerciseDto(
    val id: String,
    val revision: Int = 1,
    val name: String,
    val muscleGroup: String,
    val secondaryMuscles: List<String> = emptyList(),
    val equipment: String = "machine",
    val difficulty: String = "beginner",
    val defaultSets: Int = 3,
    val repRange: String = "10-12",
    val restSeconds: Int = 60,
    val shortBlurb: String = "",
    val formSteps: List<String> = emptyList(),
    val animationSpec: AnimationSpecDto? = null,
    val video: VideoDto? = null,
    val videoPath: String? = null,
    val videoSha256: String? = null,
    val thumbPath: String? = null,
    val thumbSha256: String? = null,
    val targetMuscle: String? = null,
    val mechanic: String? = null,
    val searchAliases: List<String> = emptyList(),
    val deprecated: Boolean = false,
)

@Serializable
data class AnimationSpecDto(
    val viewAngle: String = "",
    val posture: String = "",
    val startPose: String = "",
    val endPose: String = "",
    val equipmentProp: String = "",
    val highlightedMuscles: HighlightedMusclesDto = HighlightedMusclesDto(),
    val motionNotes: String = "",
)

@Serializable
data class HighlightedMusclesDto(
    val primary: List<String> = emptyList(),
    val secondary: List<String> = emptyList(),
)

@Serializable
data class VideoDto(
    val url: String = "",
    val title: String = "",
    val channel: String = "",
    val youtubeId: String? = null,
)

@Serializable
data class RemoteMediaEntryDto(
    val id: String,
    val videoPath: String = "",
    val videoSha256: String = "",
    val videoBytes: Long = 0L,
    val thumbPath: String = "",
    val thumbSha256: String = "",
    val thumbBytes: Long = 0L,
    val width: Int = 640,
    val height: Int = 640,
    val durationMs: Int = 2000,
)

@Serializable
data class RemoteManifestDto(
    val schemaVersion: Int = 1,
    val version: String? = null,
    val catalogVersion: Int = 1,
    val publishedAt: String = "",
    val releaseNotes: String = "",
    val catalogPath: String? = null,
    val catalogSha256: String? = null,
    val catalogBytes: Long = 0L,
    val exerciseCount: Int = 0,
    val appUpdate: RemoteAppUpdateDto? = null,
    val muscleGroups: List<MuscleGroupDto> = emptyList(),
    val splits: List<SplitDto> = emptyList(),
    val exercises: List<ExerciseDto> = emptyList(),
    val media: List<RemoteMediaEntryDto> = emptyList(),
)

@Serializable
data class RemoteAppUpdateDto(
    val latestVersionCode: Int,
    val latestVersionName: String,
    val apkUrl: String,
    val apkSha256: String = "",
    val notes: String = "",
)

// --- Domain Models ---

enum class ExercisePreference(val weight: Double, val label: String) {
    REQUIRED(Double.POSITIVE_INFINITY, "Required"),
    FAVORITE(3.0, "Favorite"),
    NEUTRAL(1.0, "Neutral"),
    DISLIKED(0.25, "Disliked"),
    BANNED(0.0, "Banned");

    companion object {
        fun fromString(raw: String?): ExercisePreference =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) } ?: NEUTRAL
    }
}

enum class WeightUnit(val symbol: String) {
    LB("lb"),
    KG("kg");

    companion object {
        fun fromString(raw: String?): WeightUnit =
            if (raw.equals("KG", ignoreCase = true)) KG else LB
    }
}

enum class WeeklyCadence(val label: String, val subtitle: String) {
    FOUR_DAY("4-Day Weekly", "Mon / Tue / Thu / Fri — full split every week"),
    THREE_DAY_ROLLING("3-Day Rolling", "Mon / Wed / Fri — A → B → C → D rolling cycle");

    companion object {
        fun fromString(raw: String?): WeeklyCadence =
            if (raw.equals("THREE_DAY_ROLLING", ignoreCase = true)) THREE_DAY_ROLLING else FOUR_DAY
    }
}

enum class RecoveryState(val label: String) {
    FRESH("Ready"),
    RECOVERING("Recovering"),
    FATIGUED("Resting"),
}

data class MuscleGroupInfo(
    val id: String,
    val name: String,
    val shortDescription: String,
    val recommendedExercisesPerSession: Int,
    val anatomyZones: List<String>,
)

data class WorkoutSplit(
    val id: String,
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

enum class EffortFeel(val label: String, val shortLabel: String) {
    EASY("Felt easy", "Easy"),
    ON_TARGET("On target", "On target"),
    HEAVY("Felt heavy", "Heavy");

    companion object {
        fun fromString(raw: String?): EffortFeel? =
            entries.firstOrNull { it.name.equals(raw, ignoreCase = true) }
    }
}

enum class ProgressionDirection {
    LEVEL_UP,
    HOLD,
}

data class ExercisePrStats(
    val exerciseId: String,
    val bestWeight: Double,
    val bestSetVolume: Double,
)

data class ProgressionSuggestion(
    val direction: ProgressionDirection,
    val headline: String,
    val detail: String,
    val suggestedWeight: Double?,
    val isPr: Boolean = false,
    val prBadgeText: String? = null,
)

data class Exercise(
    val id: String,
    val revision: Int,
    val name: String,
    val muscleGroupId: String,
    val secondaryMuscles: List<String>,
    val equipment: String,
    val difficulty: String,
    val defaultSets: Int,
    val repRange: String,
    val restSeconds: Int,
    val shortBlurb: String,
    val formSteps: List<String>,
    val viewAngle: String,
    val primaryAnatomyZones: List<String>,
    val secondaryAnatomyZones: List<String>,
    val videoUrl: String,
    val videoTitle: String,
    val videoChannel: String,
    val mediaSha256: String,
    val deprecated: Boolean,
    val preference: ExercisePreference = ExercisePreference.NEUTRAL,
    val targetMuscle: String? = null,
    val mechanic: String? = null,
    val searchAliases: List<String> = emptyList(),
)

data class MuscleRecoveryStatus(
    val muscleGroup: MuscleGroupInfo,
    val lastTrainedAtMillis: Long?,
    val hoursSinceLastTrained: Long?,
    val state: RecoveryState,
) {
    val recencyLabel: String
        get() = when {
            hoursSinceLastTrained == null -> "Fresh"
            hoursSinceLastTrained < 24 -> "Today"
            hoursSinceLastTrained < 48 -> "1d ago"
            else -> "${hoursSinceLastTrained / 24}d ago"
        }
}

data class WorkoutHistorySummary(
    val sessionId: String,
    val startedAtMillis: Long,
    val completedAtMillis: Long,
    val splitName: String,
    val group1Id: String,
    val group2Id: String,
    val totalExercises: Int,
    val totalSets: Int,
    val totalVolume: Double,
    val durationMinutes: Int = ((completedAtMillis - startedAtMillis).coerceAtLeast(60_000L) / 60_000L).toInt().coerceAtLeast(1),
)

data class SessionSetDetail(
    val setNumber: Int,
    val weight: Double,
    val reps: Int,
)

data class SessionExerciseDetail(
    val exerciseId: String,
    val exerciseName: String,
    val muscleGroupId: String,
    val sets: List<SessionSetDetail>,
    val maxWeight: Double,
    val totalVolume: Double,
    val effortFeel: EffortFeel? = null,
)

data class SessionDetailData(
    val summary: WorkoutHistorySummary,
    val exercises: List<SessionExerciseDetail>,
)

data class PreviousExercisePerformance(
    val exerciseId: String,
    val sets: List<PreviousSetRecord>,
    val lastPerformedAtMillis: Long,
    val lastEffortFeel: EffortFeel? = null,
    val suggestedWeight: Double? = null,
    val suggestionHeadline: String? = null,
    val bestWeight: Double = 0.0,
    val bestSetVolume: Double = 0.0,
)

data class PreviousSetRecord(
    val setNumber: Int,
    val weight: Double,
    val reps: Int,
)

const val DEFAULT_SYNC_BASE_URL = "https://raw.githubusercontent.com/texzone/obsidian-fitness/main/"

data class AppSettings(
    val syncManifestUrl: String = DEFAULT_SYNC_BASE_URL,
    val syncAccessToken: String = "",
    val catalogVersionLabel: String = "2.0.0",
    val catalogVersionNumber: Int = 3,
    val catalogEtag: String = "",
    val lastSyncedAtMillis: Long = 0L,
    val lastSyncNotes: String = "v2.0.0 bundled · 200 exercises & 200 3D loops ready offline",
    val weightUnit: WeightUnit = WeightUnit.LB,
    val restTimerOverrideSeconds: Int = 0,
    val weeklyCadence: WeeklyCadence = WeeklyCadence.FOUR_DAY,
    val availableAppUpdate: RemoteAppUpdateDto? = null,
)

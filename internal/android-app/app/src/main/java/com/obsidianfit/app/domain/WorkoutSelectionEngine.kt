package com.obsidianfit.app.domain

import com.obsidianfit.app.data.model.EffortFeel
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePreference
import kotlin.random.Random

enum class SessionPhase {
    BLOCK_1,
    BLOCK_TRANSITION,
    BLOCK_2,
    BONUS,
    COMPLETED,
}

data class LoggedSetDraft(
    val setNumber: Int,
    val weightText: String,
    val repsText: String,
    val completed: Boolean = false,
)

data class CompletedExerciseRecord(
    val exercise: Exercise,
    val muscleGroupId: String,
    val sets: List<LoggedSetDraft>,
    val effortFeel: EffortFeel? = null,
)

data class ActiveSessionState(
    val sessionId: String,
    val splitName: String,
    val startedAtMillis: Long,
    val block1GroupId: String,
    val block1GroupName: String,
    val block1TargetCount: Int,
    val block2GroupId: String,
    val block2GroupName: String,
    val block2TargetCount: Int,
    val phase: SessionPhase,
    val currentExercise: Exercise?,
    val currentSets: List<LoggedSetDraft>,
    val currentEffortFeel: EffortFeel? = null,
    val completedExercises: List<CompletedExerciseRecord> = emptyList(),
    val skippedInBlockIds: Set<String> = emptySet(),
    val block1CompletedCount: Int = 0,
    val block2CompletedCount: Int = 0,
    val bonusGroupId: String? = null,
    val bonusGroupName: String? = null,
    val requiredExpansionNote: String? = null,
) {
    val isSingleMuscleFocus: Boolean
        get() = block2GroupId.isBlank() || block2TargetCount <= 0

    val activeGroupId: String
        get() = when (phase) {
            SessionPhase.BLOCK_2 -> block2GroupId
            SessionPhase.BONUS -> bonusGroupId ?: block1GroupId
            else -> block1GroupId
        }

    val activeGroupName: String
        get() = when (phase) {
            SessionPhase.BLOCK_2 -> block2GroupName
            SessionPhase.BONUS -> bonusGroupName ?: block1GroupName
            else -> block1GroupName
        }

    val activeTargetCount: Int
        get() = when (phase) {
            SessionPhase.BLOCK_2 -> block2TargetCount
            SessionPhase.BONUS -> completedExercises.count { it.muscleGroupId == activeGroupId } + 1
            else -> block1TargetCount
        }

    val activeCompletedCount: Int
        get() = when (phase) {
            SessionPhase.BLOCK_2 -> block2CompletedCount
            SessionPhase.BONUS -> completedExercises.count { it.muscleGroupId == activeGroupId }
            else -> block1CompletedCount
        }

    val completedExerciseIds: Set<String>
        get() = completedExercises.map { it.exercise.id }.toSet()

    val isLastExerciseInActiveBlock: Boolean
        get() = when (phase) {
            SessionPhase.BONUS -> true
            else -> (activeCompletedCount + 1) >= activeTargetCount
        }
}

class WorkoutSelectionEngine(
    private val random: Random = Random.Default,
) {
    companion object {
        const val WEIGHT_FAVORITE = 3.0
        const val WEIGHT_NEUTRAL = 1.0
        const val WEIGHT_DISLIKED = 0.25
        const val RECENCY_PENALTY = 0.5
        const val COMPOUND_OPENING_BOOST = 2.5

        private val COMPOUND_KEYWORDS = listOf(
            "press", "squat", "deadlift", "rdl", "row", "pulldown", "pull-up",
            "chin-up", "dip", "lunge", "split squat", "step-up", "hip thrust",
            "hack squat", "goblet", "push-up", "pushup",
        )
        private val ISOLATION_OVERRIDES = listOf(
            "curl", "extension", "fly", "flye", "raise", "pushdown",
            "kickback", "calf", "crunch", "plank", "dead bug", "pallof",
            "woodchop", "face pull", "shrug", "pullover",
        )
    }

    fun isCompound(exercise: Exercise): Boolean {
        val explicit = exercise.mechanic?.trim()?.lowercase()
        if (explicit == "compound") return true
        if (explicit == "isolation") return false

        val lower = exercise.name.lowercase()
        if (ISOLATION_OVERRIDES.any { it in lower }) return false
        if (COMPOUND_KEYWORDS.any { it in lower }) return true
        return exercise.secondaryMuscles.size >= 2
    }

    fun drawNextExercise(
        allExercises: List<Exercise>,
        activeMuscleGroupId: String,
        completedIds: Set<String>,
        skippedIds: Set<String>,
        lastSessionExerciseIds: Set<String>,
        isFirstInGroup: Boolean,
        allowRepeatRound: Boolean = false,
        avoidExerciseId: String? = null,
        preferredTargetMuscle: String? = null,
        avoidEquipment: String? = null,
    ): Exercise? {
        val allInGroup = allExercises.filter {
            it.muscleGroupId == activeMuscleGroupId &&
                !it.deprecated &&
                it.preference != ExercisePreference.BANNED
        }
        if (allInGroup.isEmpty()) return null

        val unseenPool = allInGroup.filter { it.id !in completedIds }
        val groupPool = when {
            unseenPool.isNotEmpty() -> unseenPool
            allowRepeatRound -> {
                allInGroup.filter { it.id != avoidExerciseId }.ifEmpty { allInGroup }
            }
            else -> return null
        }

        // Primary pool excludes session-skipped exercises; fall back if pool exhausted
        val baseEligible = groupPool.filter { it.id !in skippedIds }.ifEmpty { groupPool }

        // Smart commercial-gym swap: prioritize same targetMuscle + different equipment first
        val targetTag = preferredTargetMuscle?.takeIf { it.isNotBlank() }
        val equipToAvoid = avoidEquipment?.takeIf { it.isNotBlank() }
        val eligible = if (targetTag != null) {
            val sameTargetDiffEquip = if (equipToAvoid != null) {
                baseEligible.filter {
                    it.targetMuscle.equals(targetTag, ignoreCase = true) &&
                        !it.equipment.equals(equipToAvoid, ignoreCase = true) &&
                        it.id != avoidExerciseId
                }
            } else {
                emptyList()
            }
            when {
                sameTargetDiffEquip.isNotEmpty() -> sameTargetDiffEquip
                else -> {
                    val sameTargetAnyEquip = baseEligible.filter {
                        it.targetMuscle.equals(targetTag, ignoreCase = true) &&
                            it.id != avoidExerciseId
                    }
                    if (sameTargetAnyEquip.isNotEmpty()) sameTargetAnyEquip else baseEligible
                }
            }
        } else {
            baseEligible
        }

        // 1. Required exercises are strictly guaranteed first (when still unseen and not doing a targeted equipment swap)
        if (unseenPool.isNotEmpty() && targetTag == null) {
            val pendingRequired = eligible.filter { it.preference == ExercisePreference.REQUIRED }
            if (pendingRequired.isNotEmpty()) {
                val requiredPool = if (isFirstInGroup) {
                    pendingRequired.filter { isCompound(it) }.ifEmpty { pendingRequired }
                } else {
                    pendingRequired
                }
                return requiredPool[random.nextInt(requiredPool.size)]
            }
        }

        // 2. Weighted random sampling
        val weighted = eligible.map { exercise ->
            val baseWeight = when (exercise.preference) {
                ExercisePreference.FAVORITE -> WEIGHT_FAVORITE
                ExercisePreference.NEUTRAL -> WEIGHT_NEUTRAL
                ExercisePreference.DISLIKED -> WEIGHT_DISLIKED
                ExercisePreference.REQUIRED -> WEIGHT_FAVORITE
                ExercisePreference.BANNED -> 0.0
            }
            val recencyFactor = if (exercise.id in lastSessionExerciseIds) RECENCY_PENALTY else 1.0
            val compoundFactor = if (isFirstInGroup && isCompound(exercise)) COMPOUND_OPENING_BOOST else 1.0
            exercise to (baseWeight * recencyFactor * compoundFactor)
        }.filter { it.second > 0.0 }

        if (weighted.isEmpty()) return null

        val totalWeight = weighted.sumOf { it.second }
        var roll = random.nextDouble(0.0, totalWeight)
        for ((exercise, weight) in weighted) {
            roll -= weight
            if (roll <= 0.0) return exercise
        }
        return weighted.last().first
    }

    fun effectiveBlockTarget(
        allExercises: List<Exercise>,
        muscleGroupId: String,
        requestedCount: Int,
    ): Pair<Int, String?> {
        val requiredCount = allExercises.count {
            it.muscleGroupId == muscleGroupId &&
                !it.deprecated &&
                it.preference == ExercisePreference.REQUIRED
        }
        val availableCount = allExercises.count {
            it.muscleGroupId == muscleGroupId &&
                !it.deprecated &&
                it.preference != ExercisePreference.BANNED
        }
        if (availableCount == 0) return 0 to null
        val expanded = maxOf(requestedCount, requiredCount).coerceAtMost(availableCount)
        val note = if (requiredCount > requestedCount) {
            "Expanded to $expanded exercises to include all $requiredCount required picks"
        } else {
            null
        }
        return expanded to note
    }
}

package com.obsidianfit.app.domain

import com.obsidianfit.app.data.local.WorkoutSetLogEntity
import com.obsidianfit.app.data.model.EffortFeel
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePrStats
import com.obsidianfit.app.data.model.ProgressionDirection
import com.obsidianfit.app.data.model.ProgressionSuggestion
import com.obsidianfit.app.data.model.WeightUnit
import kotlin.math.abs

class ProgressionEngine(
    private val selectionEngine: WorkoutSelectionEngine = WorkoutSelectionEngine(),
) {
    fun parseRepRange(repRange: String): Pair<Int, Int> {
        val nums = Regex("\\d+").findAll(repRange).map { it.value.toInt() }.toList()
        return when {
            nums.size >= 2 -> nums[0] to maxOf(nums[0], nums[1])
            nums.size == 1 -> nums[0] to nums[0]
            else -> 10 to 12
        }
    }

    fun computePrStats(allLogs: List<WorkoutSetLogEntity>): Map<String, ExercisePrStats> {
        val byExercise = mutableMapOf<String, Pair<Double, Double>>()
        for (log in allLogs) {
            if (log.reps <= 0) continue
            val vol = log.weight * log.reps
            val current = byExercise[log.exerciseId]
            val bestW = maxOf(current?.first ?: 0.0, log.weight)
            val bestV = maxOf(current?.second ?: 0.0, vol)
            byExercise[log.exerciseId] = bestW to bestV
        }
        return byExercise.mapValues { (id, pair) ->
            ExercisePrStats(
                exerciseId = id,
                bestWeight = pair.first,
                bestSetVolume = pair.second,
            )
        }
    }

    fun weightIncrementFor(exercise: Exercise, unit: WeightUnit): Double {
        val isCompound = selectionEngine.isCompound(exercise)
        val equip = exercise.equipment.lowercase()
        val isBigEquipment = equip in setOf("barbell", "machine", "cable", "smith-machine")
        return when (unit) {
            WeightUnit.LB -> if (isCompound && isBigEquipment) 5.0 else 2.5
            WeightUnit.KG -> if (isCompound && isBigEquipment) 2.5 else 1.25
        }
    }

    fun evaluateExerciseProgression(
        exercise: Exercise,
        sets: List<LoggedSetDraft>,
        weightUnit: WeightUnit,
        effortFeel: EffortFeel?,
        priorPr: ExercisePrStats?,
    ): ProgressionSuggestion? {
        val completed = sets.filter { it.completed }
        if (completed.isEmpty()) return null

        val parsed = completed.map {
            (it.weightText.toDoubleOrNull() ?: 0.0) to (it.repsText.toIntOrNull() ?: 0)
        }
        val maxWeight = parsed.maxOfOrNull { it.first } ?: 0.0
        val maxSetVol = parsed.maxOfOrNull { it.first * it.second } ?: 0.0

        val isWeightPr = priorPr != null && priorPr.bestWeight > 0.0 && maxWeight > priorPr.bestWeight
        val isVolumePr = priorPr != null && priorPr.bestSetVolume > 0.0 && maxSetVol > priorPr.bestSetVolume
        val isPr = isWeightPr || isVolumePr
        val prBadge = when {
            isWeightPr -> "NEW WEIGHT PR"
            isVolumePr -> "NEW VOLUME PR"
            else -> null
        }

        // Only evaluate double-progression banner when all sets in the exercise are checked off
        val allChecked = sets.isNotEmpty() && sets.all { it.completed }
        if (!allChecked) {
            return if (isPr) {
                ProgressionSuggestion(
                    direction = ProgressionDirection.HOLD,
                    headline = prBadge ?: "NEW PR",
                    detail = "Best mark yet on ${exercise.name}",
                    suggestedWeight = maxWeight.takeIf { it > 0.0 },
                    isPr = true,
                    prBadgeText = prBadge,
                )
            } else {
                null
            }
        }

        val (_, upperRep) = parseRepRange(exercise.repRange)
        val positiveWeights = parsed.map { it.first }.filter { it > 0.0 }
        val unitLabel = weightUnit.symbol

        // Bodyweight / zero-load movements: progress via reps
        if (positiveWeights.isEmpty()) {
            val allHitTop = parsed.all { it.second >= upperRep }
            return if (allHitTop && effortFeel != EffortFeel.HEAVY) {
                ProgressionSuggestion(
                    direction = ProgressionDirection.LEVEL_UP,
                    headline = "Ready to progress next session",
                    detail = "Hit ${sets.size}×$upperRep+ smoothly — add light load or extra reps next time",
                    suggestedWeight = null,
                    isPr = isPr,
                    prBadgeText = prBadge,
                )
            } else {
                ProgressionSuggestion(
                    direction = ProgressionDirection.HOLD,
                    headline = "Build reps next session",
                    detail = "Aim for $upperRep clean reps across all ${sets.size} sets",
                    suggestedWeight = null,
                    isPr = isPr,
                    prBadgeText = prBadge,
                )
            }
        }

        val workingWeight = positiveWeights.max()
        val sameWorkingWeight = parsed.all { abs(it.first - workingWeight) < 0.01 }
        val allHitUpperBound = parsed.size >= exercise.defaultSets.coerceAtMost(sets.size) &&
            parsed.all { it.second >= upperRep }

        val step = weightIncrementFor(exercise, weightUnit)
        return if (sameWorkingWeight && allHitUpperBound && effortFeel != EffortFeel.HEAVY) {
            val nextWeight = workingWeight + step
            ProgressionSuggestion(
                direction = ProgressionDirection.LEVEL_UP,
                headline = "+${formatWeight(step)} $unitLabel next session",
                detail = "Hit ${sets.size}×$upperRep at ${formatWeight(workingWeight)} $unitLabel — pre-filling ${formatWeight(nextWeight)} $unitLabel next time",
                suggestedWeight = nextWeight,
                isPr = isPr,
                prBadgeText = prBadge,
            )
        } else if (effortFeel == EffortFeel.HEAVY) {
            ProgressionSuggestion(
                direction = ProgressionDirection.HOLD,
                headline = "Hold ${formatWeight(workingWeight)} $unitLabel next session",
                detail = "Marked felt heavy — keep weight steady until reps feel controlled",
                suggestedWeight = workingWeight,
                isPr = isPr,
                prBadgeText = prBadge,
            )
        } else {
            ProgressionSuggestion(
                direction = ProgressionDirection.HOLD,
                headline = "Hold ${formatWeight(workingWeight)} $unitLabel next session",
                detail = "Aim for $upperRep reps across all ${sets.size} sets to unlock +${formatWeight(step)} $unitLabel",
                suggestedWeight = workingWeight,
                isPr = isPr,
                prBadgeText = prBadge,
            )
        }
    }

    fun computeNextSessionSuggestion(
        exercise: Exercise,
        lastSessionLogs: List<WorkoutSetLogEntity>,
        weightUnit: WeightUnit,
    ): ProgressionSuggestion? {
        if (lastSessionLogs.isEmpty()) return null
        val drafts = lastSessionLogs.map {
            LoggedSetDraft(
                setNumber = it.setNumber,
                weightText = formatWeight(it.weight),
                repsText = it.reps.toString(),
                completed = true,
            )
        }
        val lastFeel = lastSessionLogs.firstNotNullOfOrNull { EffortFeel.fromString(it.effortFeel) }
        return evaluateExerciseProgression(
            exercise = exercise,
            sets = drafts,
            weightUnit = weightUnit,
            effortFeel = lastFeel,
            priorPr = null,
        )
    }

    companion object {
        fun formatWeight(weight: Double): String {
            if (weight <= 0.0) return "0"
            return if (weight % 1.0 == 0.0) {
                weight.toInt().toString()
            } else {
                String.format(java.util.Locale.US, "%.2f", weight).trimEnd('0').trimEnd('.')
            }
        }
    }
}

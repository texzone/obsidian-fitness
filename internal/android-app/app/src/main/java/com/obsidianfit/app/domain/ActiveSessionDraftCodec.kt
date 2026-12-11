package com.obsidianfit.app.domain

import com.obsidianfit.app.data.model.EffortFeel
import com.obsidianfit.app.data.model.Exercise
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

@Serializable
data class LoggedSetDraftDto(
    val setNumber: Int,
    val weightText: String,
    val repsText: String,
    val completed: Boolean = false,
)

@Serializable
data class CompletedExerciseDraftDto(
    val exerciseId: String,
    val muscleGroupId: String,
    val sets: List<LoggedSetDraftDto>,
    val effortFeel: String? = null,
)

@Serializable
data class ActiveSessionDraftDto(
    val sessionId: String,
    val splitName: String,
    val startedAtMillis: Long,
    val block1GroupId: String,
    val block1GroupName: String,
    val block1TargetCount: Int,
    val block2GroupId: String,
    val block2GroupName: String,
    val block2TargetCount: Int,
    val phase: String,
    val currentExerciseId: String? = null,
    val currentSets: List<LoggedSetDraftDto> = emptyList(),
    val currentEffortFeel: String? = null,
    val completedExercises: List<CompletedExerciseDraftDto> = emptyList(),
    val skippedInBlockIds: List<String> = emptyList(),
    val block1CompletedCount: Int = 0,
    val block2CompletedCount: Int = 0,
    val bonusGroupId: String? = null,
    val bonusGroupName: String? = null,
    val requiredExpansionNote: String? = null,
)

object ActiveSessionDraftCodec {
    private val json = Json { ignoreUnknownKeys = true }

    fun encode(state: ActiveSessionState): String {
        val dto = ActiveSessionDraftDto(
            sessionId = state.sessionId,
            splitName = state.splitName,
            startedAtMillis = state.startedAtMillis,
            block1GroupId = state.block1GroupId,
            block1GroupName = state.block1GroupName,
            block1TargetCount = state.block1TargetCount,
            block2GroupId = state.block2GroupId,
            block2GroupName = state.block2GroupName,
            block2TargetCount = state.block2TargetCount,
            phase = state.phase.name,
            currentExerciseId = state.currentExercise?.id,
            currentSets = state.currentSets.map {
                LoggedSetDraftDto(it.setNumber, it.weightText, it.repsText, it.completed)
            },
            currentEffortFeel = state.currentEffortFeel?.name,
            completedExercises = state.completedExercises.map { rec ->
                CompletedExerciseDraftDto(
                    exerciseId = rec.exercise.id,
                    muscleGroupId = rec.muscleGroupId,
                    sets = rec.sets.map { LoggedSetDraftDto(it.setNumber, it.weightText, it.repsText, it.completed) },
                    effortFeel = rec.effortFeel?.name,
                )
            },
            skippedInBlockIds = state.skippedInBlockIds.toList(),
            block1CompletedCount = state.block1CompletedCount,
            block2CompletedCount = state.block2CompletedCount,
            bonusGroupId = state.bonusGroupId,
            bonusGroupName = state.bonusGroupName,
            requiredExpansionNote = state.requiredExpansionNote,
        )
        return json.encodeToString(ActiveSessionDraftDto.serializer(), dto)
    }

    fun decode(payloadJson: String, exercisesById: Map<String, Exercise>): ActiveSessionState? {
        val dto = runCatching {
            json.decodeFromString(ActiveSessionDraftDto.serializer(), payloadJson)
        }.getOrNull() ?: return null

        val phase = runCatching { SessionPhase.valueOf(dto.phase) }.getOrNull() ?: SessionPhase.BLOCK_1
        val currentEx = dto.currentExerciseId?.let { exercisesById[it] }
        if ((phase == SessionPhase.BLOCK_1 || phase == SessionPhase.BLOCK_2 || phase == SessionPhase.BONUS) && currentEx == null) {
            return null
        }

        val completed = dto.completedExercises.mapNotNull { rec ->
            val ex = exercisesById[rec.exerciseId] ?: return@mapNotNull null
            CompletedExerciseRecord(
                exercise = ex,
                muscleGroupId = rec.muscleGroupId,
                sets = rec.sets.map { LoggedSetDraft(it.setNumber, it.weightText, it.repsText, it.completed) },
                effortFeel = EffortFeel.fromString(rec.effortFeel),
            )
        }

        return ActiveSessionState(
            sessionId = dto.sessionId,
            splitName = dto.splitName,
            startedAtMillis = dto.startedAtMillis,
            block1GroupId = dto.block1GroupId,
            block1GroupName = dto.block1GroupName,
            block1TargetCount = dto.block1TargetCount,
            block2GroupId = dto.block2GroupId,
            block2GroupName = dto.block2GroupName,
            block2TargetCount = dto.block2TargetCount,
            phase = phase,
            currentExercise = currentEx,
            currentSets = dto.currentSets.map { LoggedSetDraft(it.setNumber, it.weightText, it.repsText, it.completed) },
            currentEffortFeel = EffortFeel.fromString(dto.currentEffortFeel),
            completedExercises = completed,
            skippedInBlockIds = dto.skippedInBlockIds.toSet(),
            block1CompletedCount = dto.block1CompletedCount,
            block2CompletedCount = dto.block2CompletedCount,
            bonusGroupId = dto.bonusGroupId,
            bonusGroupName = dto.bonusGroupName,
            requiredExpansionNote = dto.requiredExpansionNote,
        )
    }
}

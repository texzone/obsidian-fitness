package com.obsidianfit.app.data.local

import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExerciseDto
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleGroupDto
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.SplitDto
import com.obsidianfit.app.data.model.WorkoutSplit
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.Json

object CatalogMappers {
    private val json = Json { ignoreUnknownKeys = true }
    private val stringListSerializer = ListSerializer(String.serializer())

    fun encodeStringList(items: List<String>): String =
        json.encodeToString(stringListSerializer, items)

    fun decodeStringList(raw: String): List<String> =
        runCatching { json.decodeFromString(stringListSerializer, raw) }.getOrDefault(emptyList())

    fun MuscleGroupDto.toEntity(sortOrder: Int): MuscleGroupEntity = MuscleGroupEntity(
        id = id,
        name = name,
        shortDescription = shortDescription,
        recommendedExercisesPerSession = recommendedExercisesPerSession,
        anatomyZonesJson = encodeStringList(anatomyZones),
        sortOrder = sortOrder,
    )

    fun MuscleGroupEntity.toDomain(): MuscleGroupInfo = MuscleGroupInfo(
        id = id,
        name = name,
        shortDescription = shortDescription,
        recommendedExercisesPerSession = recommendedExercisesPerSession,
        anatomyZones = decodeStringList(anatomyZonesJson),
    )

    fun SplitDto.toEntity(): SplitEntity {
        val g1 = sessionStructure?.block1?.muscleGroup ?: muscleGroups.getOrElse(0) { "chest" }
        val c1 = sessionStructure?.block1?.recommendedCount ?: 3
        val g2 = sessionStructure?.block2?.muscleGroup ?: muscleGroups.getOrElse(1) { "triceps" }
        val c2 = sessionStructure?.block2?.recommendedCount ?: 2
        return SplitEntity(
            id = id,
            dayNumber = dayNumber,
            name = name,
            shortLabel = shortLabel.ifBlank { name },
            block1GroupId = g1,
            block1Count = c1,
            block2GroupId = g2,
            block2Count = c2,
            rationale = rationale,
            estimatedMinutes = estimatedMinutes,
        )
    }

    fun SplitEntity.toDomain(): WorkoutSplit = WorkoutSplit(
        id = id,
        dayNumber = dayNumber,
        name = name,
        shortLabel = shortLabel,
        block1GroupId = block1GroupId,
        block1Count = block1Count,
        block2GroupId = block2GroupId,
        block2Count = block2Count,
        rationale = rationale,
        estimatedMinutes = estimatedMinutes,
    )

    fun ExerciseDto.toEntity(): ExerciseEntity = ExerciseEntity(
        id = id,
        revision = revision,
        name = name,
        muscleGroupId = muscleGroup,
        secondaryMusclesJson = encodeStringList(secondaryMuscles),
        equipment = equipment,
        difficulty = difficulty,
        defaultSets = defaultSets.coerceAtLeast(1),
        repRange = repRange,
        restSeconds = restSeconds.coerceAtLeast(15),
        shortBlurb = shortBlurb,
        formStepsJson = encodeStringList(formSteps),
        viewAngle = animationSpec?.viewAngle.orEmpty(),
        primaryAnatomyZonesJson = encodeStringList(animationSpec?.highlightedMuscles?.primary.orEmpty()),
        secondaryAnatomyZonesJson = encodeStringList(animationSpec?.highlightedMuscles?.secondary.orEmpty()),
        videoUrl = video?.url.orEmpty(),
        videoTitle = video?.title.orEmpty(),
        videoChannel = video?.channel.orEmpty(),
        mediaSha256 = videoSha256.orEmpty(),
        deprecated = deprecated,
        targetMuscle = targetMuscle.orEmpty(),
        mechanic = mechanic.orEmpty(),
        searchAliasesJson = encodeStringList(searchAliases),
    )

    fun ExerciseEntity.toDomain(preference: ExercisePreference = ExercisePreference.NEUTRAL): Exercise = Exercise(
        id = id,
        revision = revision,
        name = name,
        muscleGroupId = muscleGroupId,
        secondaryMuscles = decodeStringList(secondaryMusclesJson),
        equipment = equipment,
        difficulty = difficulty,
        defaultSets = defaultSets,
        repRange = repRange,
        restSeconds = restSeconds,
        shortBlurb = shortBlurb,
        formSteps = decodeStringList(formStepsJson),
        viewAngle = viewAngle,
        primaryAnatomyZones = decodeStringList(primaryAnatomyZonesJson),
        secondaryAnatomyZones = decodeStringList(secondaryAnatomyZonesJson),
        videoUrl = videoUrl,
        videoTitle = videoTitle,
        videoChannel = videoChannel,
        mediaSha256 = mediaSha256,
        deprecated = deprecated,
        preference = preference,
        targetMuscle = targetMuscle.takeIf { it.isNotBlank() },
        mechanic = mechanic.takeIf { it.isNotBlank() },
        searchAliases = decodeStringList(searchAliasesJson),
    )
}

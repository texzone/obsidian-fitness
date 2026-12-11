package com.obsidianfit.app.domain

import com.obsidianfit.app.data.local.WorkoutSessionEntity
import com.obsidianfit.app.data.local.WorkoutSetLogEntity
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.RecoveryState
import com.obsidianfit.app.data.model.WeeklyCadence
import com.obsidianfit.app.data.model.WorkoutSplit
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

class WorkoutSelectionEngineTest {

    private fun makeExercise(
        id: String,
        name: String = id,
        muscleGroupId: String = "chest",
        secondary: List<String> = emptyList(),
        pref: ExercisePreference = ExercisePreference.NEUTRAL,
        equipment: String = "machine",
        targetMuscle: String? = null,
        mechanic: String? = null,
        searchAliases: List<String> = emptyList(),
    ) = Exercise(
        id = id,
        revision = 1,
        name = name,
        muscleGroupId = muscleGroupId,
        secondaryMuscles = secondary,
        equipment = equipment,
        difficulty = "beginner",
        defaultSets = 3,
        repRange = "10-12",
        restSeconds = 60,
        shortBlurb = "Sample blurb",
        formSteps = listOf("Step 1"),
        viewAngle = "front",
        primaryAnatomyZones = listOf("pectoralis_major_sternal"),
        secondaryAnatomyZones = emptyList(),
        videoUrl = "https://youtube.com/watch?v=test",
        videoTitle = "Demo",
        videoChannel = "PureGym",
        mediaSha256 = "",
        deprecated = false,
        preference = pref,
        targetMuscle = targetMuscle,
        mechanic = mechanic,
        searchAliases = searchAliases,
    )

    @Test
    fun requiredExercisesAreAlwaysGuaranteedFirst() {
        val engine = WorkoutSelectionEngine(Random(42))
        val pool = listOf(
            makeExercise("req_1", "Incline Dumbbell Press", pref = ExercisePreference.REQUIRED),
            makeExercise("fav_1", "Seated Chest Press", pref = ExercisePreference.FAVORITE),
            makeExercise("neu_1", "Pec Deck Fly", pref = ExercisePreference.NEUTRAL),
            makeExercise("ban_1", "Barbell Bench", pref = ExercisePreference.BANNED),
        )

        repeat(100) {
            val picked = engine.drawNextExercise(
                allExercises = pool,
                activeMuscleGroupId = "chest",
                completedIds = emptySet(),
                skippedIds = emptySet(),
                lastSessionExerciseIds = emptySet(),
                isFirstInGroup = true,
            )
            assertEquals("req_1", picked?.id)
        }
    }

    @Test
    fun bannedExercisesAreStrictlyExcluded() {
        val engine = WorkoutSelectionEngine(Random(99))
        val pool = listOf(
            makeExercise("ban_1", "Banned Press", pref = ExercisePreference.BANNED),
            makeExercise("ban_2", "Banned Fly", pref = ExercisePreference.BANNED),
            makeExercise("dis_1", "Disliked Cable Fly", pref = ExercisePreference.DISLIKED),
        )

        repeat(500) {
            val picked = engine.drawNextExercise(
                allExercises = pool,
                activeMuscleGroupId = "chest",
                completedIds = emptySet(),
                skippedIds = emptySet(),
                lastSessionExerciseIds = emptySet(),
                isFirstInGroup = false,
            )
            assertEquals("dis_1", picked?.id)
        }
    }

    @Test
    fun weightedDistributionMatchesFavorite3xNeutral1xDisliked025x() {
        val engine = WorkoutSelectionEngine(Random(12345))
        // All isolation exercises so compound boost does not skew weights
        val pool = listOf(
            makeExercise("fav", "Cable Fly", pref = ExercisePreference.FAVORITE),
            makeExercise("neu", "Pec Deck Fly", pref = ExercisePreference.NEUTRAL),
            makeExercise("dis", "Dumbbell Fly", pref = ExercisePreference.DISLIKED),
            makeExercise("ban", "Banned Fly", pref = ExercisePreference.BANNED),
        )

        val counts = mutableMapOf<String, Int>()
        val trials = 6_000
        repeat(trials) {
            val picked = engine.drawNextExercise(
                allExercises = pool,
                activeMuscleGroupId = "chest",
                completedIds = emptySet(),
                skippedIds = emptySet(),
                lastSessionExerciseIds = emptySet(),
                isFirstInGroup = false,
            )!!
            counts[picked.id] = (counts[picked.id] ?: 0) + 1
        }

        assertEquals(0, counts["ban"] ?: 0)
        // Expected probabilities: fav = 3/4.25 (70.6%), neu = 1/4.25 (23.5%), dis = 0.25/4.25 (5.9%)
        val favPct = (counts["fav"] ?: 0).toDouble() / trials
        val neuPct = (counts["neu"] ?: 0).toDouble() / trials
        val disPct = (counts["dis"] ?: 0).toDouble() / trials

        assertTrue("Expected fav ~70.6%, got $favPct", favPct in 0.67..0.74)
        assertTrue("Expected neu ~23.5%, got $neuPct", neuPct in 0.20..0.27)
        assertTrue("Expected dis ~5.9%, got $disPct", disPct in 0.04..0.08)
    }

    @Test
    fun recencyPenaltyAndCompoundOpeningBiasWork() {
        val engine = WorkoutSelectionEngine(Random(777))
        val pool = listOf(
            makeExercise("compound_fresh", "Seated Chest Press", pref = ExercisePreference.NEUTRAL),
            makeExercise("iso_recent", "Pec Deck Fly", pref = ExercisePreference.NEUTRAL),
        )
        var compoundCount = 0
        val trials = 2_000
        repeat(trials) {
            val picked = engine.drawNextExercise(
                allExercises = pool,
                activeMuscleGroupId = "chest",
                completedIds = emptySet(),
                skippedIds = emptySet(),
                lastSessionExerciseIds = setOf("iso_recent"),
                isFirstInGroup = true,
            )!!
            if (picked.id == "compound_fresh") compoundCount++
        }
        // Expected ratio: 2.5 vs 0.5 -> 5:1 (~83.3%)
        val ratio = compoundCount.toDouble() / trials
        assertTrue("Expected ~83.3% compound_fresh, got $ratio", ratio in 0.79..0.87)
    }

    @Test
    fun strictNonMixingAndPoolExhaustionRecovery() {
        val engine = WorkoutSelectionEngine(Random(7))
        val pool = listOf(
            makeExercise("ch_1", "Chest Press", muscleGroupId = "chest"),
            makeExercise("ch_2", "Pec Deck Fly", muscleGroupId = "chest"),
            makeExercise("tr_1", "Rope Pushdown", muscleGroupId = "triceps"),
            makeExercise("tr_2", "Overhead Extension", muscleGroupId = "triceps"),
        )

        // Drawing for chest must NEVER return triceps even if ch_1 is completed and ch_2 was skipped
        val recovered = engine.drawNextExercise(
            allExercises = pool,
            activeMuscleGroupId = "chest",
            completedIds = setOf("ch_1"),
            skippedIds = setOf("ch_2"),
            lastSessionExerciseIds = emptySet(),
            isFirstInGroup = false,
        )
        assertNotNull(recovered)
        assertEquals("chest", recovered!!.muscleGroupId)
        assertEquals("ch_2", recovered.id)
    }

    @Test
    fun splitRecommendationAvoidsRecentlyTrainedMuscles() {
        val recEngine = SplitRecommendationEngine()
        val now = 1_765_400_000_000L
        val groups = listOf(
            MuscleGroupInfo("chest", "Chest", "", 3, emptyList()),
            MuscleGroupInfo("triceps", "Triceps", "", 2, emptyList()),
            MuscleGroupInfo("back", "Back", "", 3, emptyList()),
            MuscleGroupInfo("biceps", "Biceps", "", 2, emptyList()),
        )
        val splits = listOf(
            WorkoutSplit("s1", 1, "Chest & Triceps", "Push", "chest", 3, "triceps", 2, "", 45),
            WorkoutSplit("s2", 2, "Back & Biceps", "Pull", "back", 3, "biceps", 2, "", 45),
        )
        // Chest & Triceps trained 12 hours ago -> FATIGUED; Back & Biceps never trained -> FRESH
        val sessions = listOf(
            WorkoutSessionEntity(
                sessionId = "sess1",
                splitName = "Chest & Triceps",
                group1Id = "chest",
                group2Id = "triceps",
                group1TargetCount = 3,
                group2TargetCount = 2,
                startedAtMillis = now - 13 * 3_600_000L,
                completedAtMillis = now - 12 * 3_600_000L,
                status = "COMPLETED",
            )
        )
        val statuses = recEngine.computeRecoveryStatuses(groups, sessions, now)
        assertEquals(RecoveryState.FATIGUED, statuses.first { it.muscleGroup.id == "chest" }.state)
        assertEquals(RecoveryState.FRESH, statuses.first { it.muscleGroup.id == "back" }.state)

        val recommended = recEngine.recommendSplit(splits, statuses, sessions, WeeklyCadence.FOUR_DAY)
        assertEquals("s2", recommended?.id)
    }

    @Test
    fun continuingMuscleGroupAllowsRepeatRoundWhileAvoidingBackToBackDuplicateAndBanned() {
        val engine = WorkoutSelectionEngine(Random(2026))
        val pool = listOf(
            makeExercise("ch_1", "Chest Press", muscleGroupId = "chest"),
            makeExercise("ch_2", "Incline Press", muscleGroupId = "chest"),
            makeExercise("ch_3", "Banned Fly", muscleGroupId = "chest", pref = ExercisePreference.BANNED),
        )

        // All non-banned chest exercises already completed in round 1
        val completedAll = setOf("ch_1", "ch_2")

        // With allowRepeatRound = false, pool is exhausted
        val stopped = engine.drawNextExercise(
            allExercises = pool,
            activeMuscleGroupId = "chest",
            completedIds = completedAll,
            skippedIds = emptySet(),
            lastSessionExerciseIds = emptySet(),
            isFirstInGroup = false,
            allowRepeatRound = false,
        )
        assertEquals(null, stopped)

        // With allowRepeatRound = true, user can continue indefinitely without repeating last exercise back-to-back or picking banned
        repeat(50) {
            val continued = engine.drawNextExercise(
                allExercises = pool,
                activeMuscleGroupId = "chest",
                completedIds = completedAll,
                skippedIds = emptySet(),
                lastSessionExerciseIds = emptySet(),
                isFirstInGroup = false,
                allowRepeatRound = true,
                avoidExerciseId = "ch_2",
            )
            assertNotNull(continued)
            assertEquals("ch_1", continued!!.id)
        }
    }

    @Test
    fun recoveryStatusesTrackBonusMuscleGroupsFromSetLogs() {
        val recEngine = SplitRecommendationEngine()
        val now = 1_765_400_000_000L
        val groups = listOf(
            MuscleGroupInfo("chest", "Chest", "", 3, emptyList()),
            MuscleGroupInfo("triceps", "Triceps", "", 2, emptyList()),
            MuscleGroupInfo("core", "Core", "", 3, emptyList()),
        )
        val sessions = listOf(
            WorkoutSessionEntity(
                sessionId = "sess-bonus",
                splitName = "Chest & Triceps",
                group1Id = "chest",
                group2Id = "triceps",
                group1TargetCount = 3,
                group2TargetCount = 2,
                startedAtMillis = now - 7_200_000L,
                completedAtMillis = now - 3_600_000L,
                status = "COMPLETED",
            )
        )
        // User continued into a bonus Core round at the end of Chest & Triceps
        val logs = listOf(
            WorkoutSetLogEntity(1L, "sess-bonus", "ab-crunch-machine", "core", 5, 1, 60.0, 15, now - 3_600_000L),
        )
        val statuses = recEngine.computeRecoveryStatuses(groups, sessions, now, logs)
        assertEquals(RecoveryState.FATIGUED, statuses.first { it.muscleGroup.id == "chest" }.state)
        assertEquals(RecoveryState.FATIGUED, statuses.first { it.muscleGroup.id == "triceps" }.state)
        assertEquals(RecoveryState.FATIGUED, statuses.first { it.muscleGroup.id == "core" }.state)
    }

    @Test
    fun explicitMechanicFieldOverridesNameHeuristicInIsCompound() {
        val engine = WorkoutSelectionEngine(Random(1))
        // Name contains "Fly" (normally isolation heuristic), but explicit mechanic = "compound" wins
        val explicitCompound = makeExercise("custom-1", "Unusual Fly Movement", mechanic = "compound")
        // Name contains "Press" (normally compound heuristic), but explicit mechanic = "isolation" wins
        val explicitIsolation = makeExercise("custom-2", "Single-Joint Press", mechanic = "isolation")
        // Null mechanic falls back to existing heuristic
        val legacyCompound = makeExercise("legacy-1", "Barbell Bench Press", mechanic = null)
        val legacyIsolation = makeExercise("legacy-2", "Cable Crossover Fly", mechanic = null)

        assertTrue(engine.isCompound(explicitCompound))
        assertTrue(!engine.isCompound(explicitIsolation))
        assertTrue(engine.isCompound(legacyCompound))
        assertTrue(!engine.isCompound(legacyIsolation))
    }

    @Test
    fun smartSwapPrioritizesSameTargetMuscleDifferentEquipmentFirst() {
        val engine = WorkoutSelectionEngine(Random(55))
        val pool = listOf(
            makeExercise("machine-incline", "Incline Machine Press", muscleGroupId = "chest", equipment = "machine", targetMuscle = "upper-chest", mechanic = "compound"),
            makeExercise("db-incline", "Incline Dumbbell Press", muscleGroupId = "chest", equipment = "dumbbell", targetMuscle = "upper-chest", mechanic = "compound"),
            makeExercise("cable-flat", "Flat Cable Fly", muscleGroupId = "chest", equipment = "cable", targetMuscle = "mid-chest", mechanic = "isolation"),
            makeExercise("machine-flat", "Flat Machine Press", muscleGroupId = "chest", equipment = "machine", targetMuscle = "mid-chest", mechanic = "compound"),
        )

        // Swapping off an occupied upper-chest machine MUST prefer upper-chest dumbbell over mid-chest alternatives
        repeat(40) {
            val swapped = engine.drawNextExercise(
                allExercises = pool,
                activeMuscleGroupId = "chest",
                completedIds = emptySet(),
                skippedIds = setOf("machine-incline"),
                lastSessionExerciseIds = emptySet(),
                isFirstInGroup = false,
                preferredTargetMuscle = "upper-chest",
                avoidEquipment = "machine",
            )
            assertEquals("db-incline", swapped?.id)
        }

        // If the same-target different-equipment partner is already skipped/completed, cleanly falls back to same muscleGroup
        val fallback = engine.drawNextExercise(
            allExercises = pool,
            activeMuscleGroupId = "chest",
            completedIds = setOf("db-incline"),
            skippedIds = setOf("machine-incline"),
            lastSessionExerciseIds = emptySet(),
            isFirstInGroup = false,
            preferredTargetMuscle = "upper-chest",
            avoidEquipment = "machine",
        )
        assertNotNull(fallback)
        assertEquals("chest", fallback!!.muscleGroupId)
        assertTrue(fallback.id == "cable-flat" || fallback.id == "machine-flat")
    }
}

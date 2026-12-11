package com.obsidianfit.app.domain

import com.obsidianfit.app.data.local.WorkoutSetLogEntity
import com.obsidianfit.app.data.model.EffortFeel
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.ProgressionDirection
import com.obsidianfit.app.data.model.WeightUnit
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ProgressionAndTimerTest {

    private val engine = ProgressionEngine()

    private fun sampleExercise(
        id: String = "machine-chest-press",
        name: String = "Machine Chest Press",
        equipment: String = "machine",
        mechanic: String? = "compound",
        repRange: String = "10-12",
    ) = Exercise(
        id = id,
        revision = 1,
        name = name,
        muscleGroupId = "chest",
        secondaryMuscles = listOf("triceps"),
        equipment = equipment,
        difficulty = "beginner",
        defaultSets = 3,
        repRange = repRange,
        restSeconds = 60,
        shortBlurb = "Press cleanly",
        formSteps = listOf("Brace"),
        viewAngle = "front",
        primaryAnatomyZones = listOf("pectoralis_major_sternal"),
        secondaryAnatomyZones = emptyList(),
        videoUrl = "",
        videoTitle = "",
        videoChannel = "",
        mediaSha256 = "",
        deprecated = false,
        preference = ExercisePreference.NEUTRAL,
        targetMuscle = "mid-chest",
        mechanic = mechanic,
        searchAliases = listOf("chest press", "seated press"),
    )

    @Test
    fun parseRepRangeHandlesRangesSingleValuesAndFallback() {
        assertEquals(8 to 12, engine.parseRepRange("8-12"))
        assertEquals(10 to 15, engine.parseRepRange("10–15 reps"))
        assertEquals(10 to 10, engine.parseRepRange("10"))
        assertEquals(10 to 12, engine.parseRepRange("AMRAP"))
    }

    @Test
    fun doubleProgressionBumpsCompoundMachineBy5LbAndDumbbellOrIsolationBy2Point5Lb() {
        val compoundMachine = sampleExercise(equipment = "machine", mechanic = "compound", repRange = "10-12")
        val dbCompound = sampleExercise(id = "db-press", equipment = "dumbbell", mechanic = "compound", repRange = "8-10")
        val cableIso = sampleExercise(id = "cable-fly", equipment = "cable", mechanic = "isolation", repRange = "12-15")

        assertEquals(5.0, engine.weightIncrementFor(compoundMachine, WeightUnit.LB), 0.001)
        assertEquals(2.5, engine.weightIncrementFor(compoundMachine, WeightUnit.KG), 0.001)
        assertEquals(2.5, engine.weightIncrementFor(dbCompound, WeightUnit.LB), 0.001)
        assertEquals(1.25, engine.weightIncrementFor(dbCompound, WeightUnit.KG), 0.001)
        assertEquals(2.5, engine.weightIncrementFor(cableIso, WeightUnit.LB), 0.001)
        assertEquals(1.25, engine.weightIncrementFor(cableIso, WeightUnit.KG), 0.001)

        val setsHitTop = listOf(
            LoggedSetDraft(1, "135", "12", completed = true),
            LoggedSetDraft(2, "135", "12", completed = true),
            LoggedSetDraft(3, "135", "12", completed = true),
        )
        val bump = engine.evaluateExerciseProgression(
            exercise = compoundMachine,
            sets = setsHitTop,
            weightUnit = WeightUnit.LB,
            effortFeel = EffortFeel.ON_TARGET,
            priorPr = null,
        )!!
        assertEquals(ProgressionDirection.LEVEL_UP, bump.direction)
        assertEquals(140.0, bump.suggestedWeight!!, 0.001)
        assertEquals("+5 lb next session", bump.headline)
    }

    @Test
    fun feltHeavyHoldsWeightEvenWhenAllSetsHitTopOfRepRange() {
        val ex = sampleExercise(equipment = "machine", mechanic = "compound", repRange = "10-12")
        val setsHitTop = listOf(
            LoggedSetDraft(1, "135", "12", completed = true),
            LoggedSetDraft(2, "135", "12", completed = true),
            LoggedSetDraft(3, "135", "12", completed = true),
        )
        val held = engine.evaluateExerciseProgression(
            exercise = ex,
            sets = setsHitTop,
            weightUnit = WeightUnit.LB,
            effortFeel = EffortFeel.HEAVY,
            priorPr = null,
        )!!
        assertEquals(ProgressionDirection.HOLD, held.direction)
        assertEquals(135.0, held.suggestedWeight!!, 0.001)
        assertTrue(held.headline.contains("Hold"))
    }

    @Test
    fun prDetectionFlagsNewWeightAndNewSingleSetVolumeRecords() {
        val ex = sampleExercise(equipment = "machine", mechanic = "compound", repRange = "8-12")
        val priorLogs = listOf(
            WorkoutSetLogEntity(1L, "s1", ex.id, "chest", 0, 1, 120.0, 10, 1000L),
            WorkoutSetLogEntity(2L, "s1", ex.id, "chest", 0, 2, 120.0, 10, 1000L),
        )
        val prMap = engine.computePrStats(priorLogs)
        val prStats = prMap[ex.id]!!
        assertEquals(120.0, prStats.bestWeight, 0.001)
        assertEquals(1200.0, prStats.bestSetVolume, 0.001)

        // New weight PR (130 x 10 = 1300)
        val newSets = listOf(
            LoggedSetDraft(1, "130", "10", completed = true),
            LoggedSetDraft(2, "130", "10", completed = true),
            LoggedSetDraft(3, "130", "10", completed = true),
        )
        val eval = engine.evaluateExerciseProgression(
            exercise = ex,
            sets = newSets,
            weightUnit = WeightUnit.LB,
            effortFeel = EffortFeel.ON_TARGET,
            priorPr = prStats,
        )!!
        assertTrue(eval.isPr)
        assertEquals("NEW WEIGHT PR", eval.prBadgeText)
        assertEquals(ProgressionDirection.HOLD, eval.direction)
    }

    @Test
    fun wallClockRestTimerDoesNotDriftAcrossDozeOrScreenLock() {
        var fakeClockMs = 100_000L
        val timer = WallClockRestTimer { fakeClockMs }

        timer.start(60)
        assertEquals(60, timer.snapshot().remainingSeconds)
        assertEquals(60, timer.snapshot().totalSeconds)
        assertTrue(timer.snapshot().isActive)

        // Simulate 45 seconds passing while screen was locked / Doze paused coroutines
        fakeClockMs += 45_000L
        assertEquals(15, timer.snapshot().remainingSeconds)
        assertFalse(timer.consumeJustFinished())

        // Add +15s while running -> 30s remaining, total stays >= remaining (60s)
        timer.addSeconds(15)
        assertEquals(30, timer.snapshot().remainingSeconds)
        assertEquals(60, timer.snapshot().totalSeconds)

        // Advance past end -> hits 0:00 and triggers completion event exactly once
        fakeClockMs += 31_000L
        assertEquals(0, timer.snapshot().remainingSeconds)
        assertFalse(timer.snapshot().isActive)
        assertTrue(timer.consumeJustFinished())
        assertFalse("Completion should only fire once", timer.consumeJustFinished())
    }

    @Test
    fun activeSessionDraftCodecRoundTripsSessionAndEffortFeel() {
        val ex1 = sampleExercise(id = "machine-chest-press", name = "Machine Chest Press")
        val ex2 = sampleExercise(id = "cable-rope-triceps-pushdown", name = "Rope Pushdown", equipment = "cable", mechanic = "isolation")
        val state = ActiveSessionState(
            sessionId = "draft-123",
            splitName = "Chest & Triceps",
            startedAtMillis = 1_765_400_000_000L,
            block1GroupId = "chest",
            block1GroupName = "Chest",
            block1TargetCount = 3,
            block2GroupId = "triceps",
            block2GroupName = "Triceps",
            block2TargetCount = 2,
            phase = SessionPhase.BLOCK_1,
            currentExercise = ex1,
            currentSets = listOf(
                LoggedSetDraft(1, "135", "12", completed = true),
                LoggedSetDraft(2, "135", "10", completed = false),
            ),
            currentEffortFeel = EffortFeel.ON_TARGET,
            completedExercises = listOf(
                CompletedExerciseRecord(
                    exercise = ex2,
                    muscleGroupId = "triceps",
                    sets = listOf(LoggedSetDraft(1, "50", "12", completed = true)),
                    effortFeel = EffortFeel.EASY,
                )
            ),
            skippedInBlockIds = setOf("pec-deck-chest-fly"),
            block1CompletedCount = 1,
            block2CompletedCount = 0,
        )

        val encoded = ActiveSessionDraftCodec.encode(state)
        val decoded = ActiveSessionDraftCodec.decode(encoded, mapOf(ex1.id to ex1, ex2.id to ex2))

        assertNotNull(decoded)
        assertEquals("draft-123", decoded!!.sessionId)
        assertEquals("Chest & Triceps", decoded.splitName)
        assertEquals(ex1.id, decoded.currentExercise?.id)
        assertEquals(EffortFeel.ON_TARGET, decoded.currentEffortFeel)
        assertEquals(2, decoded.currentSets.size)
        assertTrue(decoded.currentSets[0].completed)
        assertEquals("135", decoded.currentSets[0].weightText)
        assertEquals(1, decoded.completedExercises.size)
        assertEquals(EffortFeel.EASY, decoded.completedExercises[0].effortFeel)
        assertEquals(setOf("pec-deck-chest-fly"), decoded.skippedInBlockIds)
    }
}

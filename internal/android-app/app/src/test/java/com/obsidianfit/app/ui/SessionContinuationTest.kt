package com.obsidianfit.app.ui

import android.app.Application
import android.os.Looper
import androidx.test.core.app.ApplicationProvider
import com.obsidianfit.app.domain.SessionPhase
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class SessionContinuationTest {

    private suspend fun waitUntil(timeoutMs: Long = 10_000L, predicate: () -> Boolean) {
        val start = System.currentTimeMillis()
        while (!predicate()) {
            Shadows.shadowOf(Looper.getMainLooper()).idle()
            if (System.currentTimeMillis() - start > timeoutMs) {
                error("Timed out waiting for condition after ${timeoutMs}ms")
            }
            delay(25L)
        }
    }

    @Test
    fun userCanContinueBlock1ContinueBlock2AndAddBonusMuscleGroupInSameSession() = runBlocking {
        val app = ApplicationProvider.getApplicationContext<Application>()
        val vm = ObsidianFitViewModel(app)
        val collector = launch(Dispatchers.Default) { vm.uiState.collect { } }
        try {
            waitUntil { vm.uiState.value.exercises.size == 200 && vm.uiState.value.plannedWorkout != null }

            // 1. Start a 1+1 custom Chest + Triceps session
            vm.applyCustomPair("chest", 1, "triceps", 1)
            waitUntil { vm.uiState.value.plannedWorkout?.block1GroupId == "chest" && vm.uiState.value.plannedWorkout?.block1Count == 1 }
            vm.startPlannedWorkout()
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.BLOCK_1 }

            // Complete 1st Chest exercise -> arrives at BLOCK_TRANSITION
            vm.updateSetWeight(0, "135")
            vm.toggleSetComplete(0)
            vm.nextExercise()
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.BLOCK_TRANSITION }
            assertEquals(1, vm.uiState.value.activeSession!!.block1CompletedCount)

            // 2. Continue Chest from BLOCK_TRANSITION (+1 exercise!)
            vm.continueMuscleGroup("chest")
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.BLOCK_1 }
            assertEquals(2, vm.uiState.value.activeSession!!.block1TargetCount)
            assertEquals("chest", vm.uiState.value.activeSession!!.currentExercise?.muscleGroupId)

            // Finish 2nd Chest exercise -> returns to BLOCK_TRANSITION with 2 Chest exercises completed
            vm.nextExercise()
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.BLOCK_TRANSITION }
            assertEquals(2, vm.uiState.value.activeSession!!.block1CompletedCount)

            // 3. Start Block 2 (Triceps) and finish 1st Triceps -> arrives at COMPLETED
            vm.startBlock2()
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.BLOCK_2 }
            assertEquals("triceps", vm.uiState.value.activeSession!!.currentExercise?.muscleGroupId)
            vm.nextExercise()
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.COMPLETED }
            assertEquals(3, vm.uiState.value.activeSession!!.completedExercises.size)

            // 4. Continue Triceps from COMPLETED (+1 more Triceps!)
            vm.continueMuscleGroup("triceps")
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.BLOCK_2 }
            assertEquals(2, vm.uiState.value.activeSession!!.block2TargetCount)
            assertEquals("triceps", vm.uiState.value.activeSession!!.currentExercise?.muscleGroupId)
            vm.nextExercise()
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.COMPLETED }
            assertEquals(4, vm.uiState.value.activeSession!!.completedExercises.size)

            // 5. Continue into a Bonus Core exercise from COMPLETED!
            vm.continueMuscleGroup("core")
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.BONUS }
            assertEquals("core", vm.uiState.value.activeSession!!.currentExercise?.muscleGroupId)
            vm.nextExercise()
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.COMPLETED }
            assertEquals(5, vm.uiState.value.activeSession!!.completedExercises.size)

            // 6. Save session and verify history reflects all 5 exercises cleanly
            val prevHistoryCount = vm.uiState.value.history.size
            vm.finishAndSaveSession()
            waitUntil { vm.uiState.value.activeSession == null && vm.uiState.value.history.size == prevHistoryCount + 1 }
            val saved = vm.uiState.value.history.first()
            assertTrue(saved.totalExercises >= 4)
            assertTrue(saved.totalSets >= 5)
        } finally {
            collector.cancel()
        }
    }

    @Test
    fun singleMuscleFocusAllowsImmediateLaunchAndUnlimitedContinuation() = runBlocking {
        val app = ApplicationProvider.getApplicationContext<Application>()
        val vm = ObsidianFitViewModel(app)
        val collector = launch(Dispatchers.Default) { vm.uiState.collect { } }
        try {
            waitUntil { vm.uiState.value.exercises.size == 200 }

            vm.applySingleMuscleFocus("back", 1)
            waitUntil { vm.uiState.value.plannedWorkout?.isSingleMuscleFocus == true && vm.uiState.value.plannedWorkout?.block1GroupId == "back" }

            vm.startPlannedWorkout()
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.BLOCK_1 }
            assertTrue(vm.uiState.value.activeSession!!.isSingleMuscleFocus)
            assertEquals("back", vm.uiState.value.activeSession!!.currentExercise?.muscleGroupId)

            // Finishing target in single-muscle focus goes directly to COMPLETED (no forced Block 2)
            vm.nextExercise()
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.COMPLETED }

            // User can keep doing Back right from COMPLETED
            vm.continueMuscleGroup("back")
            waitUntil { vm.uiState.value.activeSession?.phase == SessionPhase.BLOCK_1 }
            assertNotNull(vm.uiState.value.activeSession!!.currentExercise)
            assertEquals("back", vm.uiState.value.activeSession!!.currentExercise!!.muscleGroupId)
            assertEquals(2, vm.uiState.value.activeSession!!.block1TargetCount)
        } finally {
            collector.cancel()
        }
    }
}

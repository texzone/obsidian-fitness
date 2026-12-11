package com.obsidianfit.app.ui

import android.content.Context
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.test.core.app.ApplicationProvider
import com.github.takahirom.roborazzi.captureRoboImage
import com.obsidianfit.app.data.local.CatalogMappers.toDomain
import com.obsidianfit.app.data.local.CatalogMappers.toEntity
import com.obsidianfit.app.data.media.MediaResolver
import com.obsidianfit.app.data.model.AppSettings
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.MuscleRecoveryStatus
import com.obsidianfit.app.data.model.PreviousExercisePerformance
import com.obsidianfit.app.data.model.PreviousSetRecord
import com.obsidianfit.app.data.model.RecoveryState
import com.obsidianfit.app.data.model.SeedCatalogDto
import com.obsidianfit.app.data.model.WeeklyCadence
import com.obsidianfit.app.data.model.WeightUnit
import com.obsidianfit.app.data.model.WorkoutHistorySummary
import com.obsidianfit.app.data.model.WorkoutSplit
import com.obsidianfit.app.domain.ActiveSessionState
import com.obsidianfit.app.domain.CompletedExerciseRecord
import com.obsidianfit.app.domain.LoggedSetDraft
import com.obsidianfit.app.domain.SessionPhase
import com.obsidianfit.app.ui.components.ObsidianBottomNavBar
import com.obsidianfit.app.ui.components.ObsidianTab
import com.obsidianfit.app.ui.screens.ActiveWorkoutScreen
import com.obsidianfit.app.ui.screens.LibraryScreen
import com.obsidianfit.app.ui.screens.PlannedWorkoutConfig
import com.obsidianfit.app.ui.screens.TodayScreen
import com.obsidianfit.app.ui.screens.UpdatesHistoryScreen
import com.obsidianfit.app.ui.theme.ObsidianColors
import com.obsidianfit.app.ui.theme.ObsidianFitTheme
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w393dp-h873dp-440dpi")
class ObsidianFitScreenshotTest {

    @get:Rule
    val composeRule = createComposeRule()

    private val jsonParser = Json { ignoreUnknownKeys = true }
    private lateinit var mediaResolver: MediaResolver
    private lateinit var muscleGroups: List<MuscleGroupInfo>
    private lateinit var splits: List<WorkoutSplit>
    private lateinit var exercises: List<Exercise>

    private val screenshotDir = "build/outputs/roborazzi"

    @Before
    fun loadRealSeedCatalog() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        mediaResolver = MediaResolver(context)
        val raw = context.assets.open("seed_catalog/workout-catalog.json").bufferedReader().use { it.readText() }
        val seed = jsonParser.decodeFromString<SeedCatalogDto>(raw)
        muscleGroups = seed.muscleGroups.mapIndexed { idx, dto -> dto.toEntity(idx).toDomain() }
        splits = seed.splits.map { it.toEntity().toDomain() }
        val samplePrefs = mapOf(
            "machine-chest-press" to ExercisePreference.REQUIRED,
            "incline-machine-chest-press" to ExercisePreference.FAVORITE,
            "wide-grip-lat-pulldown" to ExercisePreference.FAVORITE,
            "pec-deck-chest-fly" to ExercisePreference.DISLIKED,
        )
        exercises = seed.exercises.map { dto ->
            dto.toEntity().toDomain(samplePrefs[dto.id] ?: ExercisePreference.NEUTRAL)
        }
    }

    private fun renderWithChrome(
        tab: ObsidianTab,
        hasActiveSession: Boolean = false,
        content: @Composable () -> Unit,
    ) {
        composeRule.setContent {
            ObsidianFitTheme {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(ObsidianColors.Canvas)
                ) {
                    content()
                    ObsidianBottomNavBar(
                        selectedTab = tab,
                        hasActiveSession = hasActiveSession,
                        onSelectTab = {},
                        modifier = Modifier.align(Alignment.BottomCenter),
                    )
                }
            }
        }
        composeRule.waitForIdle()
    }

    @Test
    fun capture01TodayHome() {
        val now = 1_765_400_000_000L
        val recovery = muscleGroups.mapIndexed { idx, group ->
            val (hoursAgo, state) = when (idx) {
                0, 1 -> 120L to RecoveryState.FRESH
                2, 3 -> 18L to RecoveryState.FATIGUED
                4 -> 54L to RecoveryState.RECOVERING
                else -> null to RecoveryState.FRESH
            }
            MuscleRecoveryStatus(group, hoursAgo?.let { now - it * 3_600_000L }, hoursAgo, state)
        }
        val split = splits.first()
        val planned = PlannedWorkoutConfig(
            splitId = split.id,
            title = split.name,
            subtitle = split.shortLabel,
            block1GroupId = "chest",
            block1GroupName = "Chest",
            block1Count = 3,
            block2GroupId = "triceps",
            block2GroupName = "Triceps",
            block2Count = 2,
            estimatedMinutes = split.estimatedMinutes,
            rationale = split.rationale,
            isRecommended = true,
        )

        renderWithChrome(ObsidianTab.TODAY) {
            TodayScreen(
                plannedWorkout = planned,
                splits = splits,
                muscleGroups = muscleGroups,
                recoveryStatuses = recovery,
                settings = AppSettings(catalogVersionLabel = "1.0.0", weeklyCadence = WeeklyCadence.FOUR_DAY),
                totalExercises = exercises.size,
                completedSessionsCount = 6,
                hasActiveSession = false,
                onSelectSplit = {},
                onApplyCustomPair = { _, _, _, _ -> },
                onStartWorkout = {},
                onResumeWorkout = {},
                onOpenUpdates = {},
            )
        }
        composeRule.onRoot().captureRoboImage("$screenshotDir/01_today_home.png")
    }

    @Test
    fun capture02ActiveWorkout() {
        val ex = exercises.first { it.id == "machine-chest-press" }
        val session = ActiveSessionState(
            sessionId = "preview-1",
            splitName = "Chest & Triceps",
            startedAtMillis = 0L,
            block1GroupId = "chest",
            block1GroupName = "Chest",
            block1TargetCount = 3,
            block2GroupId = "triceps",
            block2GroupName = "Triceps",
            block2TargetCount = 2,
            phase = SessionPhase.BLOCK_1,
            currentExercise = ex,
            currentSets = listOf(
                LoggedSetDraft(1, "115", "12", completed = true),
                LoggedSetDraft(2, "125", "10", completed = false),
                LoggedSetDraft(3, "125", "10", completed = false),
            ),
            block1CompletedCount = 0,
        )
        val prev = PreviousExercisePerformance(
            exerciseId = ex.id,
            sets = listOf(
                PreviousSetRecord(1, 110.0, 12),
                PreviousSetRecord(2, 120.0, 10),
                PreviousSetRecord(3, 120.0, 10),
            ),
            lastPerformedAtMillis = 0L,
        )

        renderWithChrome(ObsidianTab.WORKOUT, hasActiveSession = true) {
            ActiveWorkoutScreen(
                session = session,
                weightUnit = WeightUnit.LB,
                previousPerformance = prev,
                videoSource = mediaResolver.resolveVideo(ex.id),
                thumbSource = mediaResolver.resolveThumbnail(ex.id),
                restRemainingSeconds = 42,
                restTotalSeconds = 60,
                onStartPlannedWorkout = {},
                onWatchVideo = {},
                onUpdateSetWeight = { _, _ -> },
                onUpdateSetReps = { _, _ -> },
                onToggleSetComplete = {},
                onAddSet = {},
                onRemoveSet = {},
                onSetPreference = { _, _ -> },
                onSwapExercise = {},
                onNextExercise = {},
                onStartBlock2 = {},
                onFinishAndSave = {},
                onDiscardSession = {},
                onRestAdd15s = {},
                onRestSkip = {},
                initialFormStepsExpanded = false,
                animatePulse = false,
                enableVideoPlayback = false,
            )
        }
        composeRule.onRoot().captureRoboImage("$screenshotDir/02_active_workout.png")
    }

    @Test
    fun capture03WorkoutFormCues() {
        val ex = exercises.first { it.id == "wide-grip-lat-pulldown" }
        val session = ActiveSessionState(
            sessionId = "preview-2",
            splitName = "Back & Biceps",
            startedAtMillis = 0L,
            block1GroupId = "back",
            block1GroupName = "Back",
            block1TargetCount = 3,
            block2GroupId = "biceps",
            block2GroupName = "Biceps",
            block2TargetCount = 2,
            phase = SessionPhase.BLOCK_1,
            currentExercise = ex,
            currentSets = listOf(
                LoggedSetDraft(1, "100", "10", completed = false),
                LoggedSetDraft(2, "100", "10", completed = false),
                LoggedSetDraft(3, "100", "10", completed = false),
            ),
            block1CompletedCount = 1,
        )

        renderWithChrome(ObsidianTab.WORKOUT, hasActiveSession = true) {
            ActiveWorkoutScreen(
                session = session,
                weightUnit = WeightUnit.LB,
                previousPerformance = null,
                videoSource = mediaResolver.resolveVideo(ex.id),
                thumbSource = mediaResolver.resolveThumbnail(ex.id),
                restRemainingSeconds = 0,
                restTotalSeconds = 0,
                onStartPlannedWorkout = {},
                onWatchVideo = {},
                onUpdateSetWeight = { _, _ -> },
                onUpdateSetReps = { _, _ -> },
                onToggleSetComplete = {},
                onAddSet = {},
                onRemoveSet = {},
                onSetPreference = { _, _ -> },
                onSwapExercise = {},
                onNextExercise = {},
                onStartBlock2 = {},
                onFinishAndSave = {},
                onDiscardSession = {},
                onRestAdd15s = {},
                onRestSkip = {},
                initialFormStepsExpanded = true,
                animatePulse = false,
                enableVideoPlayback = false,
            )
        }
        composeRule.onRoot().captureRoboImage("$screenshotDir/03_workout_form_cues.png")
    }

    @Test
    fun capture04BlockTransition() {
        val chestExercises = exercises.filter { it.muscleGroupId == "chest" }.take(3)
        val completed = chestExercises.map { ex ->
            CompletedExerciseRecord(
                exercise = ex,
                muscleGroupId = "chest",
                sets = listOf(
                    LoggedSetDraft(1, "120", "10", true),
                    LoggedSetDraft(2, "125", "10", true),
                    LoggedSetDraft(3, "125", "9", true),
                ),
            )
        }
        val session = ActiveSessionState(
            sessionId = "preview-3",
            splitName = "Chest & Triceps",
            startedAtMillis = 0L,
            block1GroupId = "chest",
            block1GroupName = "Chest",
            block1TargetCount = 3,
            block2GroupId = "triceps",
            block2GroupName = "Triceps",
            block2TargetCount = 2,
            phase = SessionPhase.BLOCK_TRANSITION,
            currentExercise = null,
            currentSets = emptyList(),
            completedExercises = completed,
            block1CompletedCount = 3,
        )

        renderWithChrome(ObsidianTab.WORKOUT, hasActiveSession = true) {
            ActiveWorkoutScreen(
                session = session,
                weightUnit = WeightUnit.LB,
                previousPerformance = null,
                videoSource = null,
                thumbSource = null,
                restRemainingSeconds = 0,
                restTotalSeconds = 0,
                onStartPlannedWorkout = {},
                onWatchVideo = {},
                onUpdateSetWeight = { _, _ -> },
                onUpdateSetReps = { _, _ -> },
                onToggleSetComplete = {},
                onAddSet = {},
                onRemoveSet = {},
                onSetPreference = { _, _ -> },
                onSwapExercise = {},
                onNextExercise = {},
                onStartBlock2 = {},
                onFinishAndSave = {},
                onDiscardSession = {},
                onRestAdd15s = {},
                onRestSkip = {},
                animatePulse = false,
                enableVideoPlayback = false,
            )
        }
        composeRule.onRoot().captureRoboImage("$screenshotDir/04_block_transition.png")
    }

    @Test
    fun capture05ExerciseLibrary() {
        renderWithChrome(ObsidianTab.LIBRARY) {
            LibraryScreen(
                exercises = exercises,
                muscleGroups = muscleGroups,
                resolveVideo = mediaResolver::resolveVideo,
                resolveThumb = mediaResolver::resolveThumbnail,
                onSetPreference = { _, _ -> },
                onWatchVideo = {},
            )
        }
        composeRule.onRoot().captureRoboImage("$screenshotDir/05_exercise_library.png")
    }

    @Test
    fun capture06UpdatesAndHistory() {
        val available3dCount = mediaResolver.countAvailableVideos(exercises.map { it.id })
        assertEquals(84, available3dCount)

        val now = 1_765_400_000_000L
        val history = listOf(
            WorkoutHistorySummary("h1", now - 86_400_000L, now - 83_000_000L, "Back & Biceps", "back", "biceps", 5, 15, 14_250.0),
            WorkoutHistorySummary("h2", now - 259_200_000L, now - 256_000_000L, "Chest & Triceps", "chest", "triceps", 5, 15, 13_680.0),
        )
        renderWithChrome(ObsidianTab.UPDATES) {
            UpdatesHistoryScreen(
                settings = AppSettings(),
                totalExercises = exercises.size,
                syncedVideosCount = available3dCount,
                history = history,
                isSyncing = false,
                syncStatusBanner = null,
                onSaveSyncConfig = { _, _ -> },
                onCheckForUpdates = { _, _ -> },
                onImportZipClicked = {},
                onInstallAppUpdate = {},
                onSelectWeightUnit = {},
                onSelectRestOverride = {},
                onSelectCadence = {},
            )
        }
        composeRule.onRoot().captureRoboImage("$screenshotDir/06_updates_and_history.png")
    }
}

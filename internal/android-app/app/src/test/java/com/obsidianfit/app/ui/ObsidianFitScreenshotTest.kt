package com.obsidianfit.app.ui

import android.content.Context
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ApplicationProvider
import com.github.takahirom.roborazzi.captureRoboImage
import com.obsidianfit.app.data.local.CatalogMappers.toDomain
import com.obsidianfit.app.data.local.CatalogMappers.toEntity
import com.obsidianfit.app.data.media.MediaResolver
import com.obsidianfit.app.data.model.AppSettings
import com.obsidianfit.app.data.model.EffortFeel
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.MuscleRecoveryStatus
import com.obsidianfit.app.data.model.PreviousExercisePerformance
import com.obsidianfit.app.data.model.PreviousSetRecord
import com.obsidianfit.app.data.model.ProgressionDirection
import com.obsidianfit.app.data.model.ProgressionSuggestion
import com.obsidianfit.app.data.model.RecoveryState
import com.obsidianfit.app.data.model.SeedCatalogDto
import com.obsidianfit.app.data.model.SessionDetailData
import com.obsidianfit.app.data.model.SessionExerciseDetail
import com.obsidianfit.app.data.model.SessionSetDetail
import com.obsidianfit.app.data.model.WeeklyCadence
import com.obsidianfit.app.data.model.WeightUnit
import com.obsidianfit.app.data.model.WorkoutHistorySummary
import com.obsidianfit.app.data.model.WorkoutSplit
import com.obsidianfit.app.domain.ActiveSessionState
import com.obsidianfit.app.domain.CompletedExerciseRecord
import com.obsidianfit.app.domain.LoggedSetDraft
import com.obsidianfit.app.domain.SessionPhase
import com.obsidianfit.app.ui.components.EffortFeelStrip
import com.obsidianfit.app.ui.components.ObsidianBottomNavBar
import com.obsidianfit.app.ui.components.ObsidianCard
import com.obsidianfit.app.ui.components.ObsidianTab
import com.obsidianfit.app.ui.components.ProgressionNudgeBanner
import com.obsidianfit.app.ui.components.RepPickerSheetContent
import com.obsidianfit.app.ui.components.WeightStepperSheetContent
import com.obsidianfit.app.ui.screens.ActiveWorkoutScreen
import com.obsidianfit.app.ui.screens.LibraryScreen
import com.obsidianfit.app.ui.screens.MonthlyConsistencyCalendarCard
import com.obsidianfit.app.ui.screens.PlannedWorkoutConfig
import com.obsidianfit.app.ui.screens.SessionDetailSheetContent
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
                settings = AppSettings(catalogVersionLabel = "2.0.0", weeklyCadence = WeeklyCadence.FOUR_DAY),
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
                LoggedSetDraft(1, "125", "12", completed = true),
                LoggedSetDraft(2, "125", "12", completed = true),
                LoggedSetDraft(3, "125", "12", completed = true),
            ),
            currentEffortFeel = EffortFeel.ON_TARGET,
            block1CompletedCount = 0,
        )
        val prev = PreviousExercisePerformance(
            exerciseId = ex.id,
            sets = listOf(
                PreviousSetRecord(1, 120.0, 12),
                PreviousSetRecord(2, 120.0, 11),
                PreviousSetRecord(3, 120.0, 10),
            ),
            lastPerformedAtMillis = 0L,
            bestWeight = 120.0,
            bestSetVolume = 1440.0,
        )
        val progression = ProgressionSuggestion(
            direction = ProgressionDirection.LEVEL_UP,
            headline = "+5 lb next session",
            detail = "Hit 3×12 at 125 lb — pre-filling 130 lb next time",
            suggestedWeight = 130.0,
            isPr = true,
            prBadgeText = "NEW WEIGHT PR",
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
                currentProgression = progression,
                sessionPrCount = 1,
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
        assertEquals(200, available3dCount)

        val now = 1_765_400_000_000L
        val history = listOf(
            WorkoutHistorySummary("h1", now - 86_400_000L, now - 83_700_000L, "Back & Biceps", "back", "biceps", 5, 15, 14_250.0, 45),
            WorkoutHistorySummary("h2", now - 259_200_000L, now - 256_680_000L, "Chest & Triceps", "chest", "triceps", 5, 15, 13_680.0, 42),
            WorkoutHistorySummary("h3", now - 432_000_000L, now - 429_600_000L, "Legs & Glutes", "quads-glutes", "hamstrings-calves", 5, 15, 18_900.0, 40),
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
                initialCalendarReferenceMillis = now,
            )
        }
        composeRule.onRoot().captureRoboImage("$screenshotDir/06_updates_and_history.png")
    }

    @Test
    fun capture07WorkoutCompleteContinue() {
        val chestExercises = exercises.filter { it.muscleGroupId == "chest" }.take(3)
        val tricepsExercises = exercises.filter { it.muscleGroupId == "triceps" }.take(2)
        val completed = chestExercises.map { ex ->
            CompletedExerciseRecord(
                exercise = ex,
                muscleGroupId = "chest",
                sets = listOf(
                    LoggedSetDraft(1, "120", "10", true),
                    LoggedSetDraft(2, "125", "10", true),
                    LoggedSetDraft(3, "125", "9", true),
                ),
                effortFeel = EffortFeel.ON_TARGET,
            )
        } + tricepsExercises.map { ex ->
            CompletedExerciseRecord(
                exercise = ex,
                muscleGroupId = "triceps",
                sets = listOf(
                    LoggedSetDraft(1, "55", "12", true),
                    LoggedSetDraft(2, "60", "12", true),
                    LoggedSetDraft(3, "60", "12", true),
                ),
                effortFeel = EffortFeel.EASY,
            )
        }
        val session = ActiveSessionState(
            sessionId = "preview-4",
            splitName = "Chest & Triceps",
            startedAtMillis = 0L,
            block1GroupId = "chest",
            block1GroupName = "Chest",
            block1TargetCount = 3,
            block2GroupId = "triceps",
            block2GroupName = "Triceps",
            block2TargetCount = 2,
            phase = SessionPhase.COMPLETED,
            currentExercise = null,
            currentSets = emptyList(),
            completedExercises = completed,
            block1CompletedCount = 3,
            block2CompletedCount = 2,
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
                muscleGroups = muscleGroups,
                onContinueMuscleGroup = {},
                sessionPrCount = 2,
                animatePulse = false,
                enableVideoPlayback = false,
            )
        }
        composeRule.onRoot().captureRoboImage("$screenshotDir/07_workout_complete_continue.png")
    }

    @Test
    fun capture08ZeroTypingSetPickers() {
        composeRule.setContent {
            ObsidianFitTheme {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(ObsidianColors.Canvas)
                        .statusBarsPadding()
                        .padding(16.dp),
                ) {
                    Column(
                        verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(16.dp),
                    ) {
                        ObsidianCard(accentGlow = true, contentPadding = 0.dp) {
                            WeightStepperSheetContent(
                                setNumber = 2,
                                initialWeightText = "125",
                                weightUnit = WeightUnit.LB,
                                isBodyweightExercise = false,
                                onWeightChanged = {},
                                onApplyToRemaining = {},
                                onDone = {},
                            )
                        }
                        ObsidianCard(accentGlow = true, contentPadding = 0.dp) {
                            RepPickerSheetContent(
                                setNumber = 2,
                                initialRepsText = "12",
                                targetRepRange = "10-12",
                                onSelectReps = {},
                                onDone = {},
                            )
                        }
                    }
                }
            }
        }
        composeRule.waitForIdle()
        composeRule.onRoot().captureRoboImage("$screenshotDir/08_zero_typing_pickers.png")
    }

    @Test
    fun capture09HistoryCalendarAndSessionDetail() {
        val now = 1_765_400_000_000L
        val summary = WorkoutHistorySummary(
            sessionId = "h1",
            startedAtMillis = now - 86_400_000L,
            completedAtMillis = now - 83_700_000L,
            splitName = "Chest & Triceps",
            group1Id = "chest",
            group2Id = "triceps",
            totalExercises = 2,
            totalSets = 6,
            totalVolume = 6_360.0,
            durationMinutes = 45,
        )
        val history = listOf(
            summary,
            WorkoutHistorySummary("h2", now - 259_200_000L, now - 256_680_000L, "Back & Biceps", "back", "biceps", 5, 15, 14_250.0, 42),
            WorkoutHistorySummary("h3", now - 432_000_000L, now - 429_600_000L, "Legs & Glutes", "quads-glutes", "hamstrings-calves", 5, 15, 18_900.0, 40),
        )
        val detail = SessionDetailData(
            summary = summary,
            exercises = listOf(
                SessionExerciseDetail(
                    exerciseId = "machine-chest-press",
                    exerciseName = "Seated Chest Press Machine",
                    muscleGroupId = "chest",
                    sets = listOf(
                        SessionSetDetail(1, 125.0, 12),
                        SessionSetDetail(2, 125.0, 12),
                        SessionSetDetail(3, 125.0, 12),
                    ),
                    maxWeight = 125.0,
                    totalVolume = 4500.0,
                    effortFeel = EffortFeel.ON_TARGET,
                ),
                SessionExerciseDetail(
                    exerciseId = "cable-rope-triceps-pushdown",
                    exerciseName = "Cable Rope Triceps Pushdown",
                    muscleGroupId = "triceps",
                    sets = listOf(
                        SessionSetDetail(1, 50.0, 12),
                        SessionSetDetail(2, 55.0, 12),
                        SessionSetDetail(3, 55.0, 12),
                    ),
                    maxWeight = 55.0,
                    totalVolume = 1860.0,
                    effortFeel = EffortFeel.EASY,
                ),
            ),
        )

        composeRule.setContent {
            ObsidianFitTheme {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(ObsidianColors.Canvas)
                        .statusBarsPadding()
                        .padding(16.dp),
                ) {
                    Column(
                        verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(14.dp),
                    ) {
                        MonthlyConsistencyCalendarCard(
                            year = 2025,
                            month = 11,
                            history = history,
                            weeklyCadence = WeeklyCadence.FOUR_DAY,
                            selectedDateKey = "2025-12-09",
                            referenceMillis = now,
                            onPrevMonth = {},
                            onNextMonth = {},
                            onSelectDate = {},
                        )
                        ObsidianCard(accentGlow = true, contentPadding = 0.dp) {
                            SessionDetailSheetContent(
                                detail = detail,
                                weightUnit = WeightUnit.LB,
                            )
                        }
                    }
                }
            }
        }
        composeRule.waitForIdle()
        composeRule.onRoot().captureRoboImage("$screenshotDir/09_history_calendar_and_detail.png")
    }

    @Test
    fun capture10ProgressionAndEffortFeel() {
        val levelUp = ProgressionSuggestion(
            direction = ProgressionDirection.LEVEL_UP,
            headline = "+5 lb next session",
            detail = "Hit 3×12 at 125 lb — pre-filling 130 lb next time",
            suggestedWeight = 130.0,
            isPr = true,
            prBadgeText = "NEW WEIGHT PR",
        )
        val holdHeavy = ProgressionSuggestion(
            direction = ProgressionDirection.HOLD,
            headline = "Hold 185 lb next session",
            detail = "Marked felt heavy — keep weight steady until reps feel controlled",
            suggestedWeight = 185.0,
            isPr = false,
            prBadgeText = null,
        )

        composeRule.setContent {
            ObsidianFitTheme {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(ObsidianColors.Canvas)
                        .statusBarsPadding()
                        .padding(18.dp),
                ) {
                    Column(
                        verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(16.dp),
                    ) {
                        ObsidianCard(accentGlow = true, contentPadding = 16.dp) {
                            EffortFeelStrip(
                                selected = EffortFeel.ON_TARGET,
                                onSelect = {},
                            )
                        }
                        ProgressionNudgeBanner(suggestion = levelUp)
                        ObsidianCard(contentPadding = 16.dp) {
                            EffortFeelStrip(
                                selected = EffortFeel.HEAVY,
                                onSelect = {},
                            )
                        }
                        ProgressionNudgeBanner(suggestion = holdHeavy)
                    }
                }
            }
        }
        composeRule.waitForIdle()
        composeRule.onRoot().captureRoboImage("$screenshotDir/10_progression_and_effort_feel.png")
    }

    @Test
    fun capture11Library200() {
        assertEquals(200, exercises.size)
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
        composeRule.onRoot().captureRoboImage("$screenshotDir/11_library_200.png")
    }

    @Test
    fun capture12SearchV12() {
        assertEquals(200, exercises.size)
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
        composeRule.onNode(hasSetTextAction()).performTextInput("incline barbell")
        composeRule.waitForIdle()
        composeRule.onRoot().captureRoboImage("$screenshotDir/12_search_v12.png")
    }
}

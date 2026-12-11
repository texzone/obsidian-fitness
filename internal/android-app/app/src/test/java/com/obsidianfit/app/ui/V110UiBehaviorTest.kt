package com.obsidianfit.app.ui

import android.content.Context
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasScrollAction
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.test.performTextInput
import androidx.test.core.app.ApplicationProvider
import com.obsidianfit.app.data.local.CatalogMappers.toDomain
import com.obsidianfit.app.data.local.CatalogMappers.toEntity
import com.obsidianfit.app.data.model.AppSettings
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.SeedCatalogDto
import com.obsidianfit.app.data.model.WeightUnit
import com.obsidianfit.app.data.model.WorkoutHistorySummary
import com.obsidianfit.app.ui.components.RepPickerSheetContent
import com.obsidianfit.app.ui.components.WeightStepperSheetContent
import com.obsidianfit.app.ui.screens.LibraryScreen
import com.obsidianfit.app.ui.screens.UpdatesHistoryScreen
import com.obsidianfit.app.ui.theme.ObsidianFitTheme
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class V110UiBehaviorTest {

    @get:Rule
    val composeRule = createComposeRule()

    private val jsonParser = Json { ignoreUnknownKeys = true }
    private lateinit var muscleGroups: List<MuscleGroupInfo>
    private lateinit var exercises: List<Exercise>

    @Before
    fun setup() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val raw = context.assets.open("seed_catalog/workout-catalog.json").bufferedReader().use { it.readText() }
        val seed = jsonParser.decodeFromString<SeedCatalogDto>(raw)
        muscleGroups = seed.muscleGroups.mapIndexed { idx, dto -> dto.toEntity(idx).toDomain() }
        exercises = seed.exercises.map { it.toEntity().toDomain(ExercisePreference.NEUTRAL) }
    }

    @Test
    fun librarySearchMatchesSearchAliasesInUi() {
        // Pick an exercise with an alias that doesn't appear verbatim in its display name
        val target = exercises.first { ex ->
            ex.searchAliases.any { alias -> !ex.name.contains(alias, ignoreCase = true) }
        }
        val aliasQuery = target.searchAliases.first { alias -> !target.name.contains(alias, ignoreCase = true) }

        composeRule.setContent {
            ObsidianFitTheme {
                LibraryScreen(
                    exercises = exercises,
                    muscleGroups = muscleGroups,
                    resolveVideo = { null },
                    resolveThumb = { null },
                    onSetPreference = { _, _ -> },
                    onWatchVideo = {},
                )
            }
        }

        composeRule.onNode(hasSetTextAction()).performTextInput(aliasQuery)
        composeRule.waitForIdle()
        composeRule.onNodeWithText(target.name).assertIsDisplayed()
    }

    @Test
    fun weightStepperIncrementsAndAppliesToRemainingSetsWithoutTyping() {
        var latestWeight = ""
        var appliedRemaining = ""

        composeRule.setContent {
            ObsidianFitTheme {
                WeightStepperSheetContent(
                    setNumber = 1,
                    initialWeightText = "100",
                    weightUnit = WeightUnit.LB,
                    isBodyweightExercise = false,
                    onWeightChanged = { latestWeight = it },
                    onApplyToRemaining = { appliedRemaining = it },
                    onDone = {},
                )
            }
        }

        composeRule.onNodeWithText("+5").performClick()
        assertEquals("105", latestWeight)

        composeRule.onNodeWithText("+2.5").performClick()
        assertEquals("107.5", latestWeight)

        composeRule.onNodeWithText("Apply to remaining sets").performClick()
        assertEquals("107.5", appliedRemaining)
    }

    @Test
    fun weightStepperShowsBwForBodyweightZero() {
        composeRule.setContent {
            ObsidianFitTheme {
                WeightStepperSheetContent(
                    setNumber = 1,
                    initialWeightText = "0",
                    weightUnit = WeightUnit.LB,
                    isBodyweightExercise = true,
                    onWeightChanged = {},
                    onApplyToRemaining = {},
                    onDone = {},
                )
            }
        }

        composeRule.onNodeWithText("BW").assertIsDisplayed()
    }

    @Test
    fun repPickerTapsSingleRepDirectly() {
        var selectedReps = ""
        var doneCalled = false

        composeRule.setContent {
            ObsidianFitTheme {
                RepPickerSheetContent(
                    setNumber = 1,
                    initialRepsText = "10",
                    targetRepRange = "8-12",
                    onSelectReps = { selectedReps = it },
                    onDone = { doneCalled = true },
                )
            }
        }

        composeRule.onNodeWithText("12").performClick()
        assertEquals("12", selectedReps)
        assert(doneCalled)
    }

    @Test
    fun historyCardClickOpensSessionDetailCallback() {
        val now = 1_765_400_000_000L
        val session = WorkoutHistorySummary(
            sessionId = "s-click",
            startedAtMillis = now - 3_600_000L,
            completedAtMillis = now,
            splitName = "Back & Biceps",
            group1Id = "back",
            group2Id = "biceps",
            totalExercises = 5,
            totalSets = 15,
            totalVolume = 14_250.0,
            durationMinutes = 45,
        )
        var clickedSessionId: String? = null

        composeRule.setContent {
            ObsidianFitTheme {
                UpdatesHistoryScreen(
                    settings = AppSettings(),
                    totalExercises = 200,
                    syncedVideosCount = 200,
                    history = listOf(session),
                    isSyncing = false,
                    syncStatusBanner = null,
                    onSaveSyncConfig = { _, _ -> },
                    onCheckForUpdates = { _, _ -> },
                    onImportZipClicked = {},
                    onInstallAppUpdate = {},
                    onSelectWeightUnit = {},
                    onSelectRestOverride = {},
                    onSelectCadence = {},
                    onSelectSession = { clickedSessionId = it.sessionId },
                    initialCalendarReferenceMillis = now,
                )
            }
        }

        composeRule.onAllNodes(hasScrollAction()).onFirst().performScrollToNode(hasText("Back & Biceps"))
        composeRule.onNodeWithText("Back & Biceps").performClick()
        assertEquals("s-click", clickedSessionId)
    }

    @Test
    fun v2AliasSearchFindsNewV2ExerciseIn200ExerciseCatalog() {
        assertEquals(200, exercises.size)
        val v2Target = exercises.first { it.id == "incline-barbell-bench-press" }
        val alias = v2Target.searchAliases.first()

        composeRule.setContent {
            ObsidianFitTheme {
                LibraryScreen(
                    exercises = exercises,
                    muscleGroups = muscleGroups,
                    resolveVideo = { null },
                    resolveThumb = { null },
                    onSetPreference = { _, _ -> },
                    onWatchVideo = {},
                )
            }
        }

        composeRule.onNodeWithText("200 / 200").assertIsDisplayed()
        composeRule.onNode(hasSetTextAction()).performTextInput(alias)
        composeRule.waitForIdle()
        composeRule.onNodeWithText(v2Target.name).assertIsDisplayed()
    }

    @Test
    fun smartSwapAcross200ExercisesPrioritizesSameTargetDifferentEquipmentForV2Movements() {
        val engine = com.obsidianfit.app.domain.WorkoutSelectionEngine(kotlin.random.Random(120))
        val target = exercises.first { it.id == "incline-barbell-bench-press" }
        repeat(25) {
            val swapped = engine.drawNextExercise(
                allExercises = exercises,
                activeMuscleGroupId = target.muscleGroupId,
                completedIds = emptySet(),
                skippedIds = setOf(target.id),
                lastSessionExerciseIds = emptySet(),
                isFirstInGroup = false,
                preferredTargetMuscle = target.targetMuscle,
                avoidEquipment = target.equipment,
            )
            org.junit.Assert.assertNotNull(swapped)
            assertEquals(target.targetMuscle, swapped!!.targetMuscle)
            org.junit.Assert.assertNotEquals(target.equipment, swapped.equipment)
        }
    }
}

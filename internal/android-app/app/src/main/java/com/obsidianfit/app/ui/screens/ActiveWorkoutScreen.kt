package com.obsidianfit.app.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowForward
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.EmojiEvents
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.material.icons.rounded.Shuffle
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.obsidianfit.app.data.media.ExerciseThumbSource
import com.obsidianfit.app.data.media.ExerciseVideoSource
import com.obsidianfit.app.data.model.EffortFeel
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.PreviousExercisePerformance
import com.obsidianfit.app.data.model.ProgressionSuggestion
import com.obsidianfit.app.data.model.WeightUnit
import com.obsidianfit.app.domain.ActiveSessionState
import com.obsidianfit.app.domain.LoggedSetDraft
import com.obsidianfit.app.domain.ProgressionEngine
import com.obsidianfit.app.domain.SessionPhase
import com.obsidianfit.app.ui.components.AnatomicalVisualStage
import com.obsidianfit.app.ui.components.EffortFeelStrip
import com.obsidianfit.app.ui.components.ObsidianCard
import com.obsidianfit.app.ui.components.ObsidianPill
import com.obsidianfit.app.ui.components.PreferenceActionStrip
import com.obsidianfit.app.ui.components.ProgressionNudgeBanner
import com.obsidianfit.app.ui.components.RepPickerSheetContent
import com.obsidianfit.app.ui.components.RestTimerBar
import com.obsidianfit.app.ui.components.WeightStepperSheetContent
import com.obsidianfit.app.ui.theme.ObsidianColors
import com.obsidianfit.app.ui.theme.ObsidianTextStyles

@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
@Composable
fun ActiveWorkoutScreen(
    session: ActiveSessionState?,
    weightUnit: WeightUnit,
    previousPerformance: PreviousExercisePerformance?,
    videoSource: ExerciseVideoSource?,
    thumbSource: ExerciseThumbSource?,
    restRemainingSeconds: Int,
    restTotalSeconds: Int,
    onStartPlannedWorkout: () -> Unit,
    onWatchVideo: (String) -> Unit,
    onUpdateSetWeight: (Int, String) -> Unit,
    onUpdateSetReps: (Int, String) -> Unit,
    onToggleSetComplete: (Int) -> Unit,
    onAddSet: () -> Unit,
    onRemoveSet: () -> Unit,
    onSetPreference: (String, ExercisePreference) -> Unit,
    onSwapExercise: () -> Unit,
    onNextExercise: () -> Unit,
    onStartBlock2: () -> Unit,
    onFinishAndSave: () -> Unit,
    onDiscardSession: () -> Unit,
    onRestAdd15s: () -> Unit,
    onRestSkip: () -> Unit,
    muscleGroups: List<MuscleGroupInfo> = emptyList(),
    onContinueMuscleGroup: (String) -> Unit = {},
    currentProgression: ProgressionSuggestion? = null,
    sessionPrCount: Int = 0,
    onApplyWeightToRemaining: (Int, String) -> Unit = { _, _ -> },
    onSelectEffortFeel: (EffortFeel?) -> Unit = {},
    initialFormStepsExpanded: Boolean = false,
    initialWeightPickerSetIndex: Int? = null,
    initialRepPickerSetIndex: Int? = null,
    animatePulse: Boolean = true,
    enableVideoPlayback: Boolean = true,
    modifier: Modifier = Modifier,
) {
    val haptics = LocalHapticFeedback.current

    if (session == null) {
        EmptyWorkoutPlaceholder(
            onStartPlannedWorkout = onStartPlannedWorkout,
            modifier = modifier,
        )
        return
    }

    when (session.phase) {
        SessionPhase.BLOCK_TRANSITION -> {
            BlockTransitionView(
                session = session,
                weightUnit = weightUnit,
                onStartBlock2 = {
                    haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                    onStartBlock2()
                },
                onContinueBlock1 = {
                    haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                    onContinueMuscleGroup(session.block1GroupId)
                },
                onFinishAndSave = {
                    haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                    onFinishAndSave()
                },
                modifier = modifier,
            )
            return
        }

        SessionPhase.COMPLETED -> {
            WorkoutCompleteView(
                session = session,
                weightUnit = weightUnit,
                muscleGroups = muscleGroups,
                sessionPrCount = sessionPrCount,
                onContinueMuscleGroup = { groupId ->
                    haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                    onContinueMuscleGroup(groupId)
                },
                onFinishAndSave = {
                    haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                    onFinishAndSave()
                },
                modifier = modifier,
            )
            return
        }

        SessionPhase.BLOCK_1, SessionPhase.BLOCK_2, SessionPhase.BONUS -> Unit
    }

    val exercise = session.currentExercise ?: return
    val isBodyweight = remember(exercise.equipment) {
        exercise.equipment.contains("bodyweight", ignoreCase = true) ||
            exercise.equipment.equals("bench", ignoreCase = true)
    }
    var formExpanded by remember(exercise.id, initialFormStepsExpanded) {
        mutableStateOf(initialFormStepsExpanded)
    }
    var weightPickerSetIndex by remember(exercise.id, initialWeightPickerSetIndex) {
        mutableStateOf(initialWeightPickerSetIndex)
    }
    var repPickerSetIndex by remember(exercise.id, initialRepPickerSetIndex) {
        mutableStateOf(initialRepPickerSetIndex)
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(ObsidianColors.Canvas)
    ) {
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding(),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 10.dp, bottom = 124.dp),
            verticalArrangement = Arrangement.spacedBy(11.dp),
        ) {
            // Strict Non-Mixing Segmented Block Progress Header
            item {
                NonMixingBlockHeader(
                    session = session,
                    onDiscard = onDiscardSession,
                )
            }

            // Active Rest Timer Bar
            if (restRemainingSeconds > 0) {
                item {
                    RestTimerBar(
                        remainingSeconds = restRemainingSeconds,
                        totalSeconds = restTotalSeconds,
                        onAdd15s = onRestAdd15s,
                        onSkip = onRestSkip,
                    )
                }
            }

            // 3D Animation & Anatomical Stage + Watch Form Video
            item {
                AnatomicalVisualStage(
                    exercise = exercise,
                    videoSource = videoSource,
                    thumbSource = thumbSource,
                    onWatchVideo = { onWatchVideo(exercise.videoUrl) },
                    animatePulse = animatePulse,
                    enableVideoPlayback = enableVideoPlayback,
                )
            }

            // Exercise Title, Muscle Pills, Short Blurb & Expandable How-To Steps
            item {
                ObsidianCard(contentPadding = 16.dp) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.Top,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = exercise.name,
                                style = MaterialTheme.typography.headlineMedium,
                            )
                            Spacer(modifier = Modifier.height(8.dp))
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(6.dp),
                                verticalArrangement = Arrangement.spacedBy(6.dp),
                            ) {
                                ObsidianPill(
                                    text = session.activeGroupName,
                                    accentColor = ObsidianColors.Cyan,
                                    filled = true,
                                )
                                exercise.secondaryMuscles.take(2).forEach { sec ->
                                    ObsidianPill(
                                        text = sec,
                                        accentColor = ObsidianColors.Cobalt,
                                        filled = true,
                                    )
                                }
                                ObsidianPill(
                                    text = exercise.difficulty.replace('-', ' ').replaceFirstChar { it.uppercase() },
                                    accentColor = ObsidianColors.TextSecondary,
                                    filled = false,
                                )
                            }
                        }
                    }

                    Spacer(modifier = Modifier.height(12.dp))

                    Text(
                        text = exercise.shortBlurb,
                        style = MaterialTheme.typography.bodyMedium.copy(
                            color = ObsidianColors.TextPrimary.copy(alpha = 0.88f),
                        ),
                    )

                    if (exercise.formSteps.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(12.dp))
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .background(ObsidianColors.Surface2)
                                .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(12.dp))
                                .clickable { formExpanded = !formExpanded }
                                .padding(horizontal = 12.dp, vertical = 10.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = "How to do it (${exercise.formSteps.size} form cues)",
                                style = MaterialTheme.typography.labelLarge.copy(color = ObsidianColors.Cyan),
                            )
                            Icon(
                                imageVector = if (formExpanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                                contentDescription = "Toggle form steps",
                                tint = ObsidianColors.Cyan,
                                modifier = Modifier.size(20.dp),
                            )
                        }

                        AnimatedVisibility(visible = formExpanded) {
                            Column(
                                modifier = Modifier.padding(top = 12.dp),
                                verticalArrangement = Arrangement.spacedBy(10.dp),
                            ) {
                                exercise.formSteps.forEachIndexed { idx, step ->
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.Top,
                                    ) {
                                        Box(
                                            modifier = Modifier
                                                .size(22.dp)
                                                .clip(CircleShape)
                                                .background(ObsidianColors.Cyan.copy(alpha = 0.16f))
                                                .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.45f), CircleShape),
                                            contentAlignment = Alignment.Center,
                                        ) {
                                            Text(
                                                text = "${idx + 1}",
                                                style = ObsidianTextStyles.monoLabel.copy(
                                                    color = ObsidianColors.Cyan,
                                                    fontWeight = FontWeight.Bold,
                                                ),
                                            )
                                        }
                                        Spacer(modifier = Modifier.width(10.dp))
                                        Text(
                                            text = step,
                                            style = MaterialTheme.typography.bodyMedium.copy(
                                                color = ObsidianColors.TextPrimary.copy(alpha = 0.9f),
                                            ),
                                            modifier = Modifier.weight(1f),
                                        )
                                    }
                                }
                            }
                        }
                    }

                    Spacer(modifier = Modifier.height(14.dp))

                    // Preference Action Strip (Require / Favorite / Dislike / Ban)
                    PreferenceActionStrip(
                        current = exercise.preference,
                        onSelect = { newPref ->
                            haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            onSetPreference(exercise.id, newPref)
                        },
                    )
                }
            }

            // Set Tracker Card (Default 3 sets, +/- sets, weight & rep inputs, haptic check-off)
            item {
                ObsidianCard(contentPadding = 16.dp) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column {
                            Text(
                                text = "SET TRACKER",
                                style = ObsidianTextStyles.eyebrow.copy(fontSize = 10.5.sp),
                            )
                            Text(
                                text = "Target ${exercise.repRange} reps · ${exercise.restSeconds}s rest",
                                style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.TextSecondary),
                            )
                        }
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            SmallCircleIconButton(
                                icon = Icons.Rounded.Remove,
                                contentDescription = "Remove set",
                                onClick = onRemoveSet,
                            )
                            Text(
                                text = "${session.currentSets.size} sets",
                                style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.TextPrimary),
                            )
                            SmallCircleIconButton(
                                icon = Icons.Rounded.Add,
                                contentDescription = "Add set",
                                onClick = onAddSet,
                            )
                        }
                    }

                    if (previousPerformance != null && previousPerformance.sets.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(8.dp))
                        val prevText = previousPerformance.sets.joinToString(" · ") { s ->
                            val w = ProgressionEngine.formatWeight(s.weight)
                            "${w}${weightUnit.symbol}×${s.reps}"
                        }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                text = "Last: $prevText",
                                style = ObsidianTextStyles.monoLabel.copy(
                                    color = ObsidianColors.Cyan.copy(alpha = 0.85f),
                                    fontSize = 10.5.sp,
                                ),
                                modifier = Modifier.weight(1f),
                            )
                            if (previousPerformance.bestWeight > 0.0) {
                                ObsidianPill(
                                    text = "PR ${ProgressionEngine.formatWeight(previousPerformance.bestWeight)}${weightUnit.symbol}",
                                    accentColor = ObsidianColors.Amber,
                                    filled = true,
                                )
                            }
                        }
                        if (!previousPerformance.suggestionHeadline.isNullOrBlank()) {
                            Spacer(modifier = Modifier.height(6.dp))
                            ObsidianPill(
                                text = "Auto-progressed: ${previousPerformance.suggestionHeadline}",
                                accentColor = ObsidianColors.Emerald,
                                filled = true,
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(12.dp))

                    // Column Headers
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("SET", style = ObsidianTextStyles.monoLabel, modifier = Modifier.width(38.dp))
                        Text(
                            "${weightUnit.symbol.uppercase()} (TAP)",
                            style = ObsidianTextStyles.monoLabel,
                            modifier = Modifier.weight(1f),
                            textAlign = TextAlign.Center,
                        )
                        Spacer(modifier = Modifier.width(10.dp))
                        Text(
                            "REPS (TAP)",
                            style = ObsidianTextStyles.monoLabel,
                            modifier = Modifier.weight(1f),
                            textAlign = TextAlign.Center,
                        )
                        Spacer(modifier = Modifier.width(12.dp))
                        Text(
                            "DONE",
                            style = ObsidianTextStyles.monoLabel,
                            modifier = Modifier.width(44.dp),
                            textAlign = TextAlign.Center,
                        )
                    }

                    Spacer(modifier = Modifier.height(8.dp))

                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        session.currentSets.forEachIndexed { idx, setDraft ->
                            SetRowEditor(
                                setDraft = setDraft,
                                isBodyweight = isBodyweight,
                                onTapWeight = {
                                    haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                    weightPickerSetIndex = idx
                                },
                                onTapReps = {
                                    haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                    repPickerSetIndex = idx
                                },
                                onToggleComplete = {
                                    haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                                    onToggleSetComplete(idx)
                                },
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(14.dp))

                    // Optional 1-tap Effort / Muscle-Feel Cue (never blocking)
                    EffortFeelStrip(
                        selected = session.currentEffortFeel,
                        onSelect = { feel ->
                            haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                            onSelectEffortFeel(feel)
                        },
                    )

                    if (currentProgression != null) {
                        Spacer(modifier = Modifier.height(12.dp))
                        ProgressionNudgeBanner(suggestion = currentProgression)
                    }
                }
            }

            // Randomized Next & Swap Controls
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    // Swap (Shuffle same muscle group)
                    Row(
                        modifier = Modifier
                            .height(54.dp)
                            .clip(RoundedCornerShape(16.dp))
                            .background(ObsidianColors.Surface2)
                            .border(1.dp, ObsidianColors.HairlineHighlight, RoundedCornerShape(16.dp))
                            .clickable {
                                haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                onSwapExercise()
                            }
                            .padding(horizontal = 18.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.Center,
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Shuffle,
                            contentDescription = "Swap exercise",
                            tint = ObsidianColors.TextPrimary,
                            modifier = Modifier.size(19.dp),
                        )
                        Spacer(modifier = Modifier.width(7.dp))
                        Text(
                            text = "Swap",
                            style = MaterialTheme.typography.titleMedium,
                        )
                    }

                    // Primary Next Exercise / Finish Block button
                    val nextLabel = when {
                        session.phase == SessionPhase.BONUS -> "Finish Bonus Exercise"
                        session.phase == SessionPhase.BLOCK_1 && session.isLastExerciseInActiveBlock &&
                            (session.isSingleMuscleFocus || session.block2CompletedCount > 0) ->
                            "Complete ${session.block1GroupName}"
                        session.phase == SessionPhase.BLOCK_1 && session.isLastExerciseInActiveBlock ->
                            "Finish ${session.block1GroupName}"
                        session.phase == SessionPhase.BLOCK_2 && session.isLastExerciseInActiveBlock ->
                            "Complete Workout"
                        else -> "Next ${session.activeGroupName}"
                    }
                    Row(
                        modifier = Modifier
                            .weight(1f)
                            .height(54.dp)
                            .clip(RoundedCornerShape(16.dp))
                            .background(
                                Brush.horizontalGradient(
                                    listOf(ObsidianColors.Cyan, Color(0xFF38D9FF))
                                )
                            )
                            .clickable {
                                haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                                onNextExercise()
                            }
                            .padding(horizontal = 18.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.Center,
                    ) {
                        Text(
                            text = nextLabel,
                            style = MaterialTheme.typography.titleMedium.copy(
                                color = Color(0xFF041016),
                                fontWeight = FontWeight.Bold,
                            ),
                            maxLines = 1,
                        )
                        Spacer(modifier = Modifier.width(8.dp))
                        Icon(
                            imageVector = Icons.AutoMirrored.Rounded.ArrowForward,
                            contentDescription = null,
                            tint = Color(0xFF041016),
                            modifier = Modifier.size(19.dp),
                        )
                    }
                }
            }
        }
    }

    val activeWeightIdx = weightPickerSetIndex
    if (activeWeightIdx != null && activeWeightIdx in session.currentSets.indices) {
        val targetSet = session.currentSets[activeWeightIdx]
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { weightPickerSetIndex = null },
            sheetState = sheetState,
            containerColor = ObsidianColors.Surface1,
            contentColor = ObsidianColors.TextPrimary,
        ) {
            WeightStepperSheetContent(
                setNumber = targetSet.setNumber,
                initialWeightText = targetSet.weightText,
                weightUnit = weightUnit,
                isBodyweightExercise = isBodyweight,
                onWeightChanged = { value -> onUpdateSetWeight(activeWeightIdx, value) },
                onApplyToRemaining = { value -> onApplyWeightToRemaining(activeWeightIdx, value) },
                onDone = { weightPickerSetIndex = null },
            )
        }
    }

    val activeRepIdx = repPickerSetIndex
    if (activeRepIdx != null && activeRepIdx in session.currentSets.indices) {
        val targetSet = session.currentSets[activeRepIdx]
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { repPickerSetIndex = null },
            sheetState = sheetState,
            containerColor = ObsidianColors.Surface1,
            contentColor = ObsidianColors.TextPrimary,
        ) {
            RepPickerSheetContent(
                setNumber = targetSet.setNumber,
                initialRepsText = targetSet.repsText,
                targetRepRange = exercise.repRange,
                onSelectReps = { reps -> onUpdateSetReps(activeRepIdx, reps) },
                onDone = { repPickerSetIndex = null },
            )
        }
    }
}

@Composable
private fun NonMixingBlockHeader(
    session: ActiveSessionState,
    onDiscard: () -> Unit,
) {
    val isBlock1 = session.phase == SessionPhase.BLOCK_1
    val isBonus = session.phase == SessionPhase.BONUS
    val b1Display = if (isBlock1) (session.block1CompletedCount + 1).coerceAtMost(session.block1TargetCount) else session.block1CompletedCount.coerceAtLeast(session.block1TargetCount)
    val b2Display = if (session.phase == SessionPhase.BLOCK_2) (session.block2CompletedCount + 1).coerceAtMost(session.block2TargetCount) else session.block2CompletedCount

    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = when {
                    isBonus -> "BONUS ROUND · ${session.activeGroupName.uppercase()}"
                    session.isSingleMuscleFocus -> "MUSCLE FOCUS · ${session.block1GroupName.uppercase()}"
                    isBlock1 -> "BLOCK 1 OF 2 · ${session.block1GroupName.uppercase()}"
                    else -> "BLOCK 2 OF 2 · ${session.block2GroupName.uppercase()}"
                },
                style = ObsidianTextStyles.eyebrow,
            )
            Box(
                modifier = Modifier
                    .size(30.dp)
                    .clip(CircleShape)
                    .background(ObsidianColors.Surface2)
                    .border(1.dp, ObsidianColors.HairlineBorder, CircleShape)
                    .clickable(onClick = onDiscard),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.Close,
                    contentDescription = "End workout",
                    tint = ObsidianColors.TextSecondary,
                    modifier = Modifier.size(16.dp),
                )
            }
        }

        if (isBonus) {
            val bonusNum = session.completedExercises.count { it.muscleGroupId == session.activeGroupId } + 1
            BlockProgressSegment(
                label = "${session.activeGroupName}  #$bonusNum · Bonus Exercise",
                active = true,
                completed = false,
                progress = 0.75f,
                modifier = Modifier.fillMaxWidth(),
            )
        } else if (session.isSingleMuscleFocus) {
            BlockProgressSegment(
                label = "${session.block1GroupName}  $b1Display/${session.block1TargetCount}",
                active = true,
                completed = false,
                progress = if (session.block1TargetCount > 0) {
                    (session.block1CompletedCount + 0.5f) / session.block1TargetCount
                } else 1f,
                modifier = Modifier.fillMaxWidth(),
            )
        } else {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                BlockProgressSegment(
                    label = "${session.block1GroupName}  $b1Display/${session.block1TargetCount}",
                    active = isBlock1,
                    completed = !isBlock1,
                    progress = if (session.block1TargetCount > 0) {
                        if (isBlock1) (session.block1CompletedCount + 0.5f) / session.block1TargetCount else 1f
                    } else 1f,
                    modifier = Modifier.weight(1f),
                )
                BlockProgressSegment(
                    label = "${session.block2GroupName}  $b2Display/${session.block2TargetCount}",
                    active = !isBlock1,
                    completed = false,
                    progress = if (!isBlock1 && session.block2TargetCount > 0) {
                        (session.block2CompletedCount + 0.5f) / session.block2TargetCount
                    } else 0f,
                    modifier = Modifier.weight(1f),
                )
            }
        }
    }
}

@Composable
private fun BlockProgressSegment(
    label: String,
    active: Boolean,
    completed: Boolean,
    progress: Float,
    modifier: Modifier = Modifier,
) {
    val borderColor = when {
        completed -> ObsidianColors.Emerald.copy(alpha = 0.6f)
        active -> ObsidianColors.Cyan.copy(alpha = 0.65f)
        else -> ObsidianColors.HairlineBorder
    }
    val barColor = if (completed) ObsidianColors.Emerald else ObsidianColors.Cyan

    Column(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(ObsidianColors.Surface1)
            .border(1.dp, borderColor, RoundedCornerShape(12.dp))
            .padding(horizontal = 10.dp, vertical = 8.dp),
    ) {
        Text(
            text = label,
            style = ObsidianTextStyles.monoLabel.copy(
                color = if (active || completed) ObsidianColors.TextPrimary else ObsidianColors.TextTertiary,
                fontSize = 10.5.sp,
            ),
            maxLines = 1,
        )
        Spacer(modifier = Modifier.height(6.dp))
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(4.dp)
                .clip(RoundedCornerShape(999.dp))
                .background(ObsidianColors.Surface2),
        ) {
            Box(
                modifier = Modifier
                    .fillMaxWidth(progress.coerceIn(0f, 1f))
                    .height(4.dp)
                    .clip(RoundedCornerShape(999.dp))
                    .background(barColor),
            )
        }
    }
}

@Composable
private fun SetRowEditor(
    setDraft: LoggedSetDraft,
    isBodyweight: Boolean,
    onTapWeight: () -> Unit,
    onTapReps: () -> Unit,
    onToggleComplete: () -> Unit,
) {
    val rowBg = if (setDraft.completed) ObsidianColors.EmeraldGlow else ObsidianColors.Surface2
    val rowBorder = if (setDraft.completed) ObsidianColors.Emerald.copy(alpha = 0.5f) else ObsidianColors.HairlineBorder

    val weightDisplay = when {
        setDraft.weightText.isBlank() || (setDraft.weightText.toDoubleOrNull() ?: 0.0) <= 0.0 ->
            if (isBodyweight) "BW" else "0"
        else -> setDraft.weightText
    }
    val weightIsPlaceholder = weightDisplay == "0" && !isBodyweight
    val repsDisplay = setDraft.repsText.ifBlank { "10" }

    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(13.dp))
            .background(rowBg)
            .border(1.dp, rowBorder, RoundedCornerShape(13.dp))
            .padding(horizontal = 8.dp, vertical = 7.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            modifier = Modifier
                .width(34.dp)
                .height(34.dp)
                .clip(RoundedCornerShape(9.dp))
                .background(ObsidianColors.Surface1),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = "${setDraft.setNumber}",
                style = ObsidianTextStyles.monoStatMedium.copy(
                    fontSize = 14.sp,
                    color = if (setDraft.completed) ObsidianColors.Emerald else ObsidianColors.TextPrimary,
                ),
            )
        }

        Spacer(modifier = Modifier.width(8.dp))

        Box(
            modifier = Modifier
                .weight(1f)
                .height(38.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(ObsidianColors.Surface1)
                .border(1.dp, ObsidianColors.HairlineHighlight, RoundedCornerShape(10.dp))
                .clickable(onClick = onTapWeight),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = weightDisplay,
                style = ObsidianTextStyles.monoStatMedium.copy(
                    fontSize = 15.sp,
                    color = when {
                        weightDisplay == "BW" -> ObsidianColors.Cyan
                        weightIsPlaceholder -> ObsidianColors.TextTertiary
                        else -> ObsidianColors.TextPrimary
                    },
                ),
            )
        }

        Spacer(modifier = Modifier.width(8.dp))

        Box(
            modifier = Modifier
                .weight(1f)
                .height(38.dp)
                .clip(RoundedCornerShape(10.dp))
                .background(ObsidianColors.Surface1)
                .border(1.dp, ObsidianColors.HairlineHighlight, RoundedCornerShape(10.dp))
                .clickable(onClick = onTapReps),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = repsDisplay,
                style = ObsidianTextStyles.monoStatMedium.copy(
                    fontSize = 15.sp,
                    color = ObsidianColors.TextPrimary,
                ),
            )
        }

        Spacer(modifier = Modifier.width(10.dp))

        Box(
            modifier = Modifier
                .size(38.dp)
                .clip(RoundedCornerShape(11.dp))
                .background(if (setDraft.completed) ObsidianColors.Emerald else ObsidianColors.Surface1)
                .border(
                    1.dp,
                    if (setDraft.completed) ObsidianColors.Emerald else ObsidianColors.HairlineHighlight,
                    RoundedCornerShape(11.dp),
                )
                .clickable(onClick = onToggleComplete),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = Icons.Rounded.Check,
                contentDescription = "Complete set",
                tint = if (setDraft.completed) Color(0xFF041016) else ObsidianColors.TextSecondary,
                modifier = Modifier.size(19.dp),
            )
        }
    }
}

@Composable
private fun SmallCircleIconButton(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    contentDescription: String,
    onClick: () -> Unit,
) {
    Box(
        modifier = Modifier
            .size(28.dp)
            .clip(CircleShape)
            .background(ObsidianColors.Surface2)
            .border(1.dp, ObsidianColors.HairlineBorder, CircleShape)
            .clickable(onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = contentDescription,
            tint = ObsidianColors.TextPrimary,
            modifier = Modifier.size(15.dp),
        )
    }
}

@Composable
private fun BlockTransitionView(
    session: ActiveSessionState,
    weightUnit: WeightUnit,
    onStartBlock2: () -> Unit,
    onContinueBlock1: () -> Unit,
    onFinishAndSave: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val block1Records = session.completedExercises.filter { it.muscleGroupId == session.block1GroupId }
    val block1Sets = block1Records.sumOf { rec -> rec.sets.count { it.completed }.coerceAtLeast(rec.sets.size) }
    val block1Vol = block1Records.sumOf { rec ->
        rec.sets.sumOf { (it.weightText.toDoubleOrNull() ?: 0.0) * (it.repsText.toIntOrNull() ?: 0) }
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(ObsidianColors.Canvas)
            .statusBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(start = 22.dp, end = 22.dp, top = 24.dp, bottom = 112.dp),
        contentAlignment = Alignment.Center,
    ) {
        ObsidianCard(accentGlow = true, contentPadding = 24.dp) {
            Box(
                modifier = Modifier
                    .size(56.dp)
                    .clip(CircleShape)
                    .background(ObsidianColors.EmeraldGlow)
                    .border(1.dp, ObsidianColors.Emerald.copy(alpha = 0.65f), CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.CheckCircle,
                    contentDescription = null,
                    tint = ObsidianColors.Emerald,
                    modifier = Modifier.size(30.dp),
                )
            }

            Spacer(modifier = Modifier.height(16.dp))

            Text(
                text = "BLOCK 1 COMPLETE",
                style = ObsidianTextStyles.eyebrow.copy(color = ObsidianColors.Emerald),
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = "${session.block1GroupName} Crushed",
                style = MaterialTheme.typography.headlineLarge,
            )
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = "Your ${session.block1GroupName} target is done. Keep pushing with more ${session.block1GroupName} exercises or shift cleanly into ${session.block2GroupName}.",
                style = MaterialTheme.typography.bodyMedium,
            )

            Spacer(modifier = Modifier.height(20.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                MetricTile(label = "EXERCISES", value = "${block1Records.size}", modifier = Modifier.weight(1f))
                MetricTile(label = "SETS", value = "$block1Sets", modifier = Modifier.weight(1f))
                MetricTile(
                    label = "VOLUME (${weightUnit.symbol.uppercase()})",
                    value = java.text.NumberFormat.getIntegerInstance().format(block1Vol.toInt()),
                    modifier = Modifier.weight(1.25f),
                )
            }

            Spacer(modifier = Modifier.height(20.dp))

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(ObsidianColors.Surface2)
                    .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.4f), RoundedCornerShape(14.dp))
                    .padding(14.dp),
            ) {
                Column {
                    Text(
                        text = "UP NEXT · BLOCK 2 OF 2",
                        style = ObsidianTextStyles.eyebrow.copy(fontSize = 10.sp),
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "${session.block2GroupName} · ${session.block2TargetCount} exercises",
                        style = MaterialTheme.typography.titleLarge,
                    )
                }
            }

            Spacer(modifier = Modifier.height(18.dp))

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(54.dp)
                    .clip(RoundedCornerShape(16.dp))
                    .background(ObsidianColors.Cyan)
                    .clickable(onClick = onStartBlock2),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.Bolt,
                    contentDescription = null,
                    tint = Color(0xFF041016),
                )
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = "Start ${session.block2GroupName} Block",
                    style = MaterialTheme.typography.titleMedium.copy(
                        color = Color(0xFF041016),
                        fontWeight = FontWeight.Bold,
                    ),
                )
            }

            Spacer(modifier = Modifier.height(10.dp))

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(50.dp)
                    .clip(RoundedCornerShape(15.dp))
                    .background(ObsidianColors.Cyan.copy(alpha = 0.12f))
                    .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.55f), RoundedCornerShape(15.dp))
                    .clickable(onClick = onContinueBlock1),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.Add,
                    contentDescription = null,
                    tint = ObsidianColors.Cyan,
                    modifier = Modifier.size(19.dp),
                )
                Spacer(modifier = Modifier.width(7.dp))
                Text(
                    text = "Continue ${session.block1GroupName} (+1 Exercise)",
                    style = MaterialTheme.typography.titleMedium.copy(
                        color = ObsidianColors.Cyan,
                        fontWeight = FontWeight.SemiBold,
                    ),
                )
            }

            Spacer(modifier = Modifier.height(10.dp))

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .clickable(onClick = onFinishAndSave)
                    .padding(vertical = 8.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "Finish & Save ${session.block1GroupName} Only",
                    style = MaterialTheme.typography.labelLarge.copy(
                        color = ObsidianColors.TextSecondary,
                    ),
                )
            }
        }
    }
}

@Composable
private fun WorkoutCompleteView(
    session: ActiveSessionState,
    weightUnit: WeightUnit,
    muscleGroups: List<MuscleGroupInfo>,
    sessionPrCount: Int = 0,
    onContinueMuscleGroup: (String) -> Unit,
    onFinishAndSave: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val totalSets = session.completedExercises.sumOf { rec ->
        rec.sets.count { it.completed }.coerceAtLeast(rec.sets.size)
    }
    val totalVol = session.completedExercises.sumOf { rec ->
        rec.sets.sumOf { (it.weightText.toDoubleOrNull() ?: 0.0) * (it.repsText.toIntOrNull() ?: 0) }
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(ObsidianColors.Canvas)
            .statusBarsPadding()
            .verticalScroll(rememberScrollState())
            .padding(start = 22.dp, end = 22.dp, top = 24.dp, bottom = 112.dp),
        contentAlignment = Alignment.Center,
    ) {
        ObsidianCard(accentGlow = true, contentPadding = 22.dp) {
            Box(
                modifier = Modifier
                    .size(56.dp)
                    .clip(CircleShape)
                    .background(ObsidianColors.CyanGlow)
                    .border(1.dp, ObsidianColors.Cyan, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.EmojiEvents,
                    contentDescription = null,
                    tint = ObsidianColors.Cyan,
                    modifier = Modifier.size(28.dp),
                )
            }

            Spacer(modifier = Modifier.height(14.dp))

            Text(text = "SESSION COMPLETE", style = ObsidianTextStyles.eyebrow)
            Spacer(modifier = Modifier.height(4.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(text = session.splitName, style = MaterialTheme.typography.headlineLarge)
                if (sessionPrCount > 0) {
                    ObsidianPill(
                        text = "$sessionPrCount NEW PR${if (sessionPrCount > 1) "S" else ""}",
                        accentColor = ObsidianColors.Amber,
                        filled = true,
                    )
                }
            }
            Spacer(modifier = Modifier.height(6.dp))
            Text(
                text = "Save now to update recovery timers, or keep going with more exercises from any muscle group.",
                style = MaterialTheme.typography.bodyMedium,
            )

            Spacer(modifier = Modifier.height(18.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                MetricTile("EXERCISES", "${session.completedExercises.size}", Modifier.weight(1f))
                MetricTile("SETS", "$totalSets", Modifier.weight(1f))
                MetricTile(
                    label = "VOLUME (${weightUnit.symbol.uppercase()})",
                    value = java.text.NumberFormat.getIntegerInstance().format(totalVol.toInt()),
                    modifier = Modifier.weight(1.25f),
                )
            }

            Spacer(modifier = Modifier.height(18.dp))

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(54.dp)
                    .clip(RoundedCornerShape(16.dp))
                    .background(ObsidianColors.Cyan)
                    .clickable(onClick = onFinishAndSave),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "Save Session & Return Home",
                    style = MaterialTheme.typography.titleMedium.copy(
                        color = Color(0xFF041016),
                        fontWeight = FontWeight.Bold,
                    ),
                )
            }

            Spacer(modifier = Modifier.height(18.dp))

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(15.dp))
                    .background(ObsidianColors.Surface2)
                    .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(15.dp))
                    .padding(14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Text(
                    text = "WANT TO KEEP GOING?",
                    style = ObsidianTextStyles.eyebrow.copy(fontSize = 10.sp),
                )

                if (session.isSingleMuscleFocus) {
                    ContinueMuscleButton(
                        label = "Continue ${session.block1GroupName} (+1 Exercise)",
                        onClick = { onContinueMuscleGroup(session.block1GroupId) },
                        modifier = Modifier.fillMaxWidth(),
                    )
                } else {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        ContinueMuscleButton(
                            label = "+ More ${session.block2GroupName}",
                            onClick = { onContinueMuscleGroup(session.block2GroupId) },
                            modifier = Modifier.weight(1f),
                        )
                        ContinueMuscleButton(
                            label = "+ More ${session.block1GroupName}",
                            onClick = { onContinueMuscleGroup(session.block1GroupId) },
                            modifier = Modifier.weight(1f),
                        )
                    }
                }

                val bonusId = session.bonusGroupId
                val bonusName = session.bonusGroupName
                if (!bonusId.isNullOrBlank() && !bonusName.isNullOrBlank() &&
                    bonusId != session.block1GroupId && bonusId != session.block2GroupId
                ) {
                    ContinueMuscleButton(
                        label = "+ More $bonusName",
                        onClick = { onContinueMuscleGroup(bonusId) },
                        modifier = Modifier.fillMaxWidth(),
                    )
                }

                val otherGroups = muscleGroups.filter {
                    it.id != session.block1GroupId && it.id != session.block2GroupId
                }
                if (otherGroups.isNotEmpty()) {
                    Text(
                        text = "Add another muscle group",
                        style = MaterialTheme.typography.bodyMedium.copy(
                            fontSize = 11.5.sp,
                            color = ObsidianColors.TextTertiary,
                        ),
                    )
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(otherGroups, key = { it.id }) { group ->
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(10.dp))
                                    .background(ObsidianColors.Surface1)
                                    .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(10.dp))
                                    .clickable { onContinueMuscleGroup(group.id) }
                                    .padding(horizontal = 11.dp, vertical = 7.dp),
                            ) {
                                Text(
                                    text = "+ ${group.name}",
                                    style = MaterialTheme.typography.labelMedium.copy(
                                        color = ObsidianColors.TextPrimary,
                                    ),
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ContinueMuscleButton(
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Row(
        modifier = modifier
            .height(44.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(ObsidianColors.Cyan.copy(alpha = 0.14f))
            .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.55f), RoundedCornerShape(12.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Center,
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelLarge.copy(
                color = ObsidianColors.Cyan,
                fontWeight = FontWeight.SemiBold,
                fontSize = 12.5.sp,
            ),
            maxLines = 1,
        )
    }
}

@Composable
private fun MetricTile(label: String, value: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(13.dp))
            .background(ObsidianColors.Surface2)
            .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(13.dp))
            .padding(vertical = 12.dp, horizontal = 10.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            text = value,
            style = ObsidianTextStyles.monoStatMedium.copy(color = ObsidianColors.Cyan),
            maxLines = 1,
        )
        Spacer(modifier = Modifier.height(3.dp))
        Text(
            text = label,
            style = ObsidianTextStyles.monoLabel.copy(fontSize = 9.5.sp),
        )
    }
}

@Composable
private fun EmptyWorkoutPlaceholder(
    onStartPlannedWorkout: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier = modifier
            .fillMaxSize()
            .background(ObsidianColors.Canvas)
            .padding(24.dp),
        contentAlignment = Alignment.Center,
    ) {
        ObsidianCard(accentGlow = true, contentPadding = 24.dp) {
            Text("NO ACTIVE SESSION", style = ObsidianTextStyles.eyebrow)
            Spacer(modifier = Modifier.height(6.dp))
            Text("Ready when you are", style = MaterialTheme.typography.headlineMedium)
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = "Launch today's complementary split to start Block 1 with randomized weighted exercise selection and 3D form loops.",
                style = MaterialTheme.typography.bodyMedium,
            )
            Spacer(modifier = Modifier.height(18.dp))
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(50.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(ObsidianColors.Cyan)
                    .clickable(onClick = onStartPlannedWorkout),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "Start Today's Workout",
                    style = MaterialTheme.typography.titleMedium.copy(
                        color = Color(0xFF041016),
                        fontWeight = FontWeight.Bold,
                    ),
                )
            }
        }
    }
}

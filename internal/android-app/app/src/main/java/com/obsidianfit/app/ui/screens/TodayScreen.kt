package com.obsidianfit.app.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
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
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowForward
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Check
import androidx.compose.material.icons.rounded.CloudDone
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.SwapHoriz
import androidx.compose.material.icons.rounded.Tune
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.obsidianfit.app.data.model.AppSettings
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.MuscleRecoveryStatus
import com.obsidianfit.app.data.model.RecoveryState
import com.obsidianfit.app.data.model.WorkoutSplit
import com.obsidianfit.app.ui.components.ObsidianCard
import com.obsidianfit.app.ui.components.ObsidianPill
import com.obsidianfit.app.ui.components.RecoveryRingChip
import com.obsidianfit.app.ui.theme.ObsidianColors
import com.obsidianfit.app.ui.theme.ObsidianTextStyles

data class PlannedWorkoutConfig(
    val splitId: String?,
    val title: String,
    val subtitle: String,
    val block1GroupId: String,
    val block1GroupName: String,
    val block1Count: Int,
    val block2GroupId: String,
    val block2GroupName: String,
    val block2Count: Int,
    val estimatedMinutes: Int,
    val rationale: String,
    val isRecommended: Boolean = true,
) {
    val isSingleMuscleFocus: Boolean
        get() = block2GroupId.isBlank() || block2Count <= 0
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TodayScreen(
    plannedWorkout: PlannedWorkoutConfig?,
    splits: List<WorkoutSplit>,
    muscleGroups: List<MuscleGroupInfo>,
    recoveryStatuses: List<MuscleRecoveryStatus>,
    settings: AppSettings,
    totalExercises: Int,
    completedSessionsCount: Int,
    hasActiveSession: Boolean,
    onSelectSplit: (WorkoutSplit) -> Unit,
    onApplyCustomPair: (group1Id: String, count1: Int, group2Id: String, count2: Int) -> Unit,
    onSelectSingleMuscle: (groupId: String, count: Int) -> Unit = { _, _ -> },
    onStartWorkout: () -> Unit,
    onResumeWorkout: () -> Unit,
    onOpenUpdates: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var showSplitSheet by remember { mutableStateOf(false) }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(ObsidianColors.Canvas)
    ) {
        // Subtle ambient cyan spotlight at top
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(260.dp)
                .background(
                    Brush.verticalGradient(
                        listOf(ObsidianColors.Cyan.copy(alpha = 0.08f), Color.Transparent)
                    )
                )
        )

        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding(),
            contentPadding = PaddingValues(start = 18.dp, end = 18.dp, top = 14.dp, bottom = 112.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            // Top Brand Header + Catalog Sync Badge
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column {
                        Text(
                            text = "OBSIDIAN FIT",
                            style = ObsidianTextStyles.eyebrow,
                        )
                        Spacer(modifier = Modifier.height(2.dp))
                        Text(
                            text = "Ready to train, Ali",
                            style = MaterialTheme.typography.headlineLarge,
                        )
                    }
                    Row(
                        modifier = Modifier
                            .clip(RoundedCornerShape(999.dp))
                            .background(ObsidianColors.Surface1)
                            .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(999.dp))
                            .clickable(onClick = onOpenUpdates)
                            .padding(horizontal = 10.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.CloudDone,
                            contentDescription = null,
                            tint = ObsidianColors.Cyan,
                            modifier = Modifier.size(14.dp),
                        )
                        Spacer(modifier = Modifier.width(5.dp))
                        Text(
                            text = "v${settings.catalogVersionLabel} · $totalExercises",
                            style = ObsidianTextStyles.monoLabel.copy(
                                color = ObsidianColors.TextPrimary,
                                fontSize = 10.5.sp,
                            ),
                        )
                    }
                }
            }

            // Active session resume banner if one is already in progress
            if (hasActiveSession) {
                item {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(16.dp))
                            .background(ObsidianColors.EmeraldGlow)
                            .border(1.dp, ObsidianColors.Emerald.copy(alpha = 0.55f), RoundedCornerShape(16.dp))
                            .clickable(onClick = onResumeWorkout)
                            .padding(horizontal = 16.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween,
                    ) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(
                                modifier = Modifier
                                    .size(9.dp)
                                    .clip(CircleShape)
                                    .background(ObsidianColors.Emerald),
                            )
                            Spacer(modifier = Modifier.width(10.dp))
                            Column {
                                Text(
                                    text = "SESSION IN PROGRESS",
                                    style = ObsidianTextStyles.eyebrow.copy(
                                        color = ObsidianColors.Emerald,
                                        fontSize = 10.sp,
                                    ),
                                )
                                Text(
                                    text = "Tap to jump back into your live sets",
                                    style = MaterialTheme.typography.bodyMedium.copy(
                                        color = ObsidianColors.TextPrimary,
                                    ),
                                )
                            }
                        }
                        Icon(
                            imageVector = Icons.AutoMirrored.Rounded.ArrowForward,
                            contentDescription = "Resume",
                            tint = ObsidianColors.Emerald,
                        )
                    }
                }
            }

            // Hero Today's Complementary Split Card
            if (plannedWorkout != null) {
                item {
                    val g1Recovery = recoveryStatuses.firstOrNull { it.muscleGroup.id == plannedWorkout.block1GroupId }
                    val g2Recovery = recoveryStatuses.firstOrNull { it.muscleGroup.id == plannedWorkout.block2GroupId }

                    ObsidianCard(accentGlow = true, contentPadding = 20.dp) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            ObsidianPill(
                                text = when {
                                    plannedWorkout.isSingleMuscleFocus -> "MUSCLE FOCUS"
                                    plannedWorkout.isRecommended -> "RECOMMENDED SPLIT"
                                    else -> "CUSTOM PAIR"
                                },
                                accentColor = ObsidianColors.Cyan,
                                filled = true,
                            )
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Icon(
                                    imageVector = Icons.Rounded.Schedule,
                                    contentDescription = null,
                                    tint = ObsidianColors.TextSecondary,
                                    modifier = Modifier.size(14.dp),
                                )
                                Spacer(modifier = Modifier.width(4.dp))
                                Text(
                                    text = "~${plannedWorkout.estimatedMinutes} MIN",
                                    style = ObsidianTextStyles.monoLabel,
                                )
                            }
                        }

                        Spacer(modifier = Modifier.height(14.dp))

                        // Dramatic Sequential Flow Headline: BLOCK 1 -> BLOCK 2 or SINGLE MUSCLE FOCUS
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Text(
                                text = plannedWorkout.block1GroupName.uppercase(),
                                style = MaterialTheme.typography.headlineMedium.copy(
                                    color = ObsidianColors.TextPrimary,
                                    fontSize = 22.sp,
                                ),
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                            if (plannedWorkout.isSingleMuscleFocus) {
                                Spacer(modifier = Modifier.width(8.dp))
                                Text(
                                    text = "FOCUS",
                                    style = MaterialTheme.typography.headlineMedium.copy(
                                        color = ObsidianColors.Cyan,
                                        fontSize = 22.sp,
                                    ),
                                    maxLines = 1,
                                )
                            } else {
                                Spacer(modifier = Modifier.width(8.dp))
                                Icon(
                                    imageVector = Icons.AutoMirrored.Rounded.ArrowForward,
                                    contentDescription = "then",
                                    tint = ObsidianColors.Cyan,
                                    modifier = Modifier.size(20.dp),
                                )
                                Spacer(modifier = Modifier.width(8.dp))
                                Text(
                                    text = plannedWorkout.block2GroupName.uppercase(),
                                    style = MaterialTheme.typography.headlineMedium.copy(
                                        color = ObsidianColors.Cyan,
                                        fontSize = 22.sp,
                                    ),
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f, fill = false),
                                )
                            }
                        }

                        Spacer(modifier = Modifier.height(8.dp))

                        Text(
                            text = plannedWorkout.rationale,
                            style = MaterialTheme.typography.bodyMedium,
                        )

                        Spacer(modifier = Modifier.height(16.dp))

                        // Non-Mixing Block 1 -> Block 2 Architecture Preview (or Single Muscle Focus)
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                        ) {
                            BlockSummaryBox(
                                blockLabel = if (plannedWorkout.isSingleMuscleFocus) "FOCUSED BLOCK · UNLIMITED" else "BLOCK 1 · FIRST",
                                groupName = plannedWorkout.block1GroupName,
                                exerciseCount = plannedWorkout.block1Count,
                                recovery = g1Recovery,
                                accentColor = ObsidianColors.Cyan,
                                modifier = Modifier.weight(1f),
                            )
                            if (!plannedWorkout.isSingleMuscleFocus) {
                                BlockSummaryBox(
                                    blockLabel = "BLOCK 2 · FINISH",
                                    groupName = plannedWorkout.block2GroupName,
                                    exerciseCount = plannedWorkout.block2Count,
                                    recovery = g2Recovery,
                                    accentColor = ObsidianColors.Cobalt,
                                    modifier = Modifier.weight(1f),
                                )
                            }
                        }

                        Spacer(modifier = Modifier.height(18.dp))

                        // Primary Electric Cyan CTA
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(54.dp)
                                .clip(RoundedCornerShape(16.dp))
                                .background(
                                    Brush.horizontalGradient(
                                        listOf(ObsidianColors.Cyan, Color(0xFF38D9FF))
                                    )
                                )
                                .clickable(onClick = if (hasActiveSession) onResumeWorkout else onStartWorkout)
                                .padding(horizontal = 20.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Bolt,
                                contentDescription = null,
                                tint = Color(0xFF041016),
                                modifier = Modifier.size(21.dp),
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = if (hasActiveSession) "Resume Active Workout" else "Start Today's Workout",
                                style = MaterialTheme.typography.titleMedium.copy(
                                    color = Color(0xFF041016),
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 15.5.sp,
                                ),
                            )
                        }

                        Spacer(modifier = Modifier.height(10.dp))

                        // Secondary Switch Split / Custom Pair trigger
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(13.dp))
                                .background(ObsidianColors.Surface2)
                                .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(13.dp))
                                .clickable { showSplitSheet = true }
                                .padding(vertical = 11.dp, horizontal = 14.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Tune,
                                contentDescription = null,
                                tint = ObsidianColors.TextSecondary,
                                modifier = Modifier.size(16.dp),
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = "Switch Split or Custom Pair",
                                style = MaterialTheme.typography.labelLarge.copy(
                                    color = ObsidianColors.TextPrimary,
                                ),
                            )
                        }
                    }
                }
            }

            // Muscle Recovery Overview Strip (Tap any muscle group to train or repeat anytime)
            item {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column {
                            Text(
                                text = "MUSCLE RECOVERY",
                                style = ObsidianTextStyles.eyebrow.copy(color = ObsidianColors.TextSecondary),
                            )
                            Text(
                                text = "Tap any muscle to focus or repeat anytime",
                                style = MaterialTheme.typography.bodyMedium.copy(
                                    fontSize = 11.5.sp,
                                    color = ObsidianColors.TextTertiary,
                                ),
                            )
                        }
                        Text(
                            text = settings.weeklyCadence.label,
                            style = ObsidianTextStyles.monoLabel,
                        )
                    }
                    LazyRow(
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        items(recoveryStatuses, key = { it.muscleGroup.id }) { status ->
                            val isSelectedFocus = plannedWorkout?.isSingleMuscleFocus == true &&
                                plannedWorkout.block1GroupId == status.muscleGroup.id
                            RecoveryRingChip(
                                status = status,
                                selected = isSelectedFocus,
                                onClick = { onSelectSingleMuscle(status.muscleGroup.id, 3) },
                            )
                        }
                    }
                }
            }

            // Quick Split Cadence & Gym Stats Card
            item {
                ObsidianCard(contentPadding = 16.dp) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "SMART NON-MIXING ENGINE",
                                style = ObsidianTextStyles.eyebrow.copy(fontSize = 10.sp),
                            )
                            Spacer(modifier = Modifier.height(4.dp))
                            Text(
                                text = "Finish Block 1 completely before Block 2 starts. Tap Next for weighted random picks tuned by your Required, Favorite & Ban states.",
                                style = MaterialTheme.typography.bodyMedium,
                            )
                        }
                        Spacer(modifier = Modifier.width(14.dp))
                        Column(
                            horizontalAlignment = Alignment.End,
                            modifier = Modifier
                                .clip(RoundedCornerShape(14.dp))
                                .background(ObsidianColors.Surface2)
                                .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(14.dp))
                                .padding(horizontal = 14.dp, vertical = 10.dp),
                        ) {
                            Text(
                                text = "$completedSessionsCount",
                                style = ObsidianTextStyles.monoStatLarge.copy(color = ObsidianColors.Cyan),
                            )
                            Text(
                                text = "SESSIONS",
                                style = ObsidianTextStyles.monoLabel.copy(fontSize = 9.sp),
                            )
                        }
                    }
                }
            }
        }
    }

    if (showSplitSheet && plannedWorkout != null) {
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { showSplitSheet = false },
            sheetState = sheetState,
            containerColor = ObsidianColors.Surface1,
            contentColor = ObsidianColors.TextPrimary,
        ) {
            SwitchSplitSheetContent(
                current = plannedWorkout,
                splits = splits,
                muscleGroups = muscleGroups,
                onSelectSplit = { split ->
                    onSelectSplit(split)
                    showSplitSheet = false
                },
                onApplyCustom = { g1, c1, g2, c2 ->
                    onApplyCustomPair(g1, c1, g2, c2)
                    showSplitSheet = false
                },
                onApplySingleMuscle = { g1, c1 ->
                    onSelectSingleMuscle(g1, c1)
                    showSplitSheet = false
                },
            )
        }
    }
}

@Composable
private fun BlockSummaryBox(
    blockLabel: String,
    groupName: String,
    exerciseCount: Int,
    recovery: MuscleRecoveryStatus?,
    accentColor: Color,
    modifier: Modifier = Modifier,
) {
    val recColor = when (recovery?.state) {
        RecoveryState.FATIGUED -> ObsidianColors.Rose
        RecoveryState.RECOVERING -> ObsidianColors.Amber
        else -> ObsidianColors.Emerald
    }
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(14.dp))
            .background(ObsidianColors.Surface2)
            .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(14.dp))
            .padding(12.dp),
    ) {
        Text(
            text = blockLabel,
            style = ObsidianTextStyles.monoLabel.copy(
                fontSize = 9.5.sp,
                color = accentColor,
            ),
        )
        Spacer(modifier = Modifier.height(4.dp))
        Text(
            text = groupName,
            style = MaterialTheme.typography.titleMedium,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Spacer(modifier = Modifier.height(6.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "$exerciseCount exercises",
                style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.TextPrimary),
            )
            Text(
                text = recovery?.recencyLabel ?: "Fresh",
                style = ObsidianTextStyles.monoLabel.copy(color = recColor, fontSize = 10.sp),
            )
        }
    }
}

@Composable
private fun SwitchSplitSheetContent(
    current: PlannedWorkoutConfig,
    splits: List<WorkoutSplit>,
    muscleGroups: List<MuscleGroupInfo>,
    onSelectSplit: (WorkoutSplit) -> Unit,
    onApplyCustom: (String, Int, String, Int) -> Unit,
    onApplySingleMuscle: (String, Int) -> Unit,
) {
    var singleMuscleMode by remember(current) { mutableStateOf(current.isSingleMuscleFocus) }
    var group1Id by remember(current) { mutableStateOf(current.block1GroupId) }
    var group2Id by remember(current) {
        mutableStateOf(
            current.block2GroupId.ifBlank {
                muscleGroups.firstOrNull { it.id != current.block1GroupId }?.id.orEmpty()
            }
        )
    }
    var count1 by remember(current) { mutableIntStateOf(current.block1Count.coerceIn(1, 12)) }
    var count2 by remember(current) { mutableIntStateOf(current.block2Count.coerceIn(1, 12)) }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp)
            .padding(bottom = 32.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Text(
            text = "Choose Today's Split",
            style = MaterialTheme.typography.headlineMedium,
        )
        Text(
            text = "Pick a curated commercial-gym pairing or build a custom 2-block sequence.",
            style = MaterialTheme.typography.bodyMedium,
        )

        splits.forEach { split ->
            val selected = current.splitId == split.id
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(15.dp))
                    .background(if (selected) ObsidianColors.Cyan.copy(alpha = 0.12f) else ObsidianColors.Surface2)
                    .border(
                        1.dp,
                        if (selected) ObsidianColors.Cyan.copy(alpha = 0.6f) else ObsidianColors.HairlineBorder,
                        RoundedCornerShape(15.dp),
                    )
                    .clickable { onSelectSplit(split) }
                    .padding(14.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "DAY ${split.dayNumber} · ${split.shortLabel.uppercase()}",
                        style = ObsidianTextStyles.monoLabel.copy(
                            color = if (selected) ObsidianColors.Cyan else ObsidianColors.TextSecondary,
                            fontSize = 10.sp,
                        ),
                    )
                    Spacer(modifier = Modifier.height(3.dp))
                    Text(
                        text = split.name,
                        style = MaterialTheme.typography.titleMedium,
                    )
                    Spacer(modifier = Modifier.height(2.dp))
                    Text(
                        text = "${split.block1Count} + ${split.block2Count} exercises · ~${split.estimatedMinutes} min",
                        style = MaterialTheme.typography.bodyMedium.copy(fontSize = 12.sp),
                    )
                }
                if (selected) {
                    Icon(
                        imageVector = Icons.Rounded.Check,
                        contentDescription = "Selected",
                        tint = ObsidianColors.Cyan,
                    )
                }
            }
        }

        Spacer(modifier = Modifier.height(4.dp))

        Text(
            text = "CUSTOM SEQUENCE",
            style = ObsidianTextStyles.eyebrow,
        )

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            listOf(false to "2-Block Pair", true to "Single Muscle Focus").forEach { (isSingle, label) ->
                val selected = singleMuscleMode == isSingle
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(11.dp))
                        .background(if (selected) ObsidianColors.Cyan.copy(alpha = 0.16f) else ObsidianColors.Surface2)
                        .border(
                            1.dp,
                            if (selected) ObsidianColors.Cyan else ObsidianColors.HairlineBorder,
                            RoundedCornerShape(11.dp),
                        )
                        .clickable { singleMuscleMode = isSingle }
                        .padding(vertical = 9.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = label,
                        style = MaterialTheme.typography.labelMedium.copy(
                            color = if (selected) ObsidianColors.Cyan else ObsidianColors.TextSecondary,
                            fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
                        ),
                    )
                }
            }
        }

        // Block 1 selector + stepper
        CustomBlockSelectorRow(
            label = if (singleMuscleMode) "Target Muscle Group" else "Block 1 (First)",
            selectedGroupId = group1Id,
            exerciseCount = count1,
            muscleGroups = muscleGroups,
            onSelectGroup = { id ->
                group1Id = id
                if (group2Id == id) {
                    group2Id = muscleGroups.firstOrNull { it.id != id }?.id ?: group2Id
                }
            },
            onChangeCount = { count1 = it.coerceIn(1, 12) },
        )

        if (!singleMuscleMode) {
            // Swap order button
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center,
            ) {
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(ObsidianColors.Surface2)
                        .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(999.dp))
                        .clickable {
                            val tmpG = group1Id
                            group1Id = group2Id
                            group2Id = tmpG
                            val tmpC = count1
                            count1 = count2
                            count2 = tmpC
                        }
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        imageVector = Icons.Rounded.SwapHoriz,
                        contentDescription = "Swap order",
                        tint = ObsidianColors.Cyan,
                        modifier = Modifier.size(16.dp),
                    )
                    Spacer(modifier = Modifier.width(6.dp))
                    Text(
                        text = "Swap Block Order",
                        style = MaterialTheme.typography.labelMedium.copy(color = ObsidianColors.TextPrimary),
                    )
                }
            }

            // Block 2 selector + stepper
            CustomBlockSelectorRow(
                label = "Block 2 (Second)",
                selectedGroupId = group2Id,
                exerciseCount = count2,
                muscleGroups = muscleGroups.filter { it.id != group1Id },
                onSelectGroup = { group2Id = it },
                onChangeCount = { count2 = it.coerceIn(1, 12) },
            )
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(48.dp)
                .clip(RoundedCornerShape(14.dp))
                .background(ObsidianColors.Cyan)
                .clickable {
                    if (singleMuscleMode) {
                        onApplySingleMuscle(group1Id, count1)
                    } else {
                        onApplyCustom(group1Id, count1, group2Id, count2)
                    }
                },
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = if (singleMuscleMode) "Apply Muscle Focus" else "Apply Custom Sequence",
                style = MaterialTheme.typography.titleMedium.copy(
                    color = Color(0xFF041016),
                    fontWeight = FontWeight.Bold,
                ),
            )
        }
    }
}

@Composable
private fun CustomBlockSelectorRow(
    label: String,
    selectedGroupId: String,
    exerciseCount: Int,
    muscleGroups: List<MuscleGroupInfo>,
    onSelectGroup: (String) -> Unit,
    onChangeCount: (Int) -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(text = label, style = MaterialTheme.typography.labelLarge)
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Box(
                    modifier = Modifier
                        .size(28.dp)
                        .clip(CircleShape)
                        .background(ObsidianColors.Surface2)
                        .border(1.dp, ObsidianColors.HairlineBorder, CircleShape)
                        .clickable { onChangeCount(exerciseCount - 1) },
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(Icons.Rounded.Remove, contentDescription = "Less", modifier = Modifier.size(16.dp))
                }
                Text(
                    text = "$exerciseCount ex",
                    style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.TextPrimary),
                )
                Box(
                    modifier = Modifier
                        .size(28.dp)
                        .clip(CircleShape)
                        .background(ObsidianColors.Surface2)
                        .border(1.dp, ObsidianColors.HairlineBorder, CircleShape)
                        .clickable { onChangeCount(exerciseCount + 1) },
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(Icons.Rounded.Add, contentDescription = "More", modifier = Modifier.size(16.dp))
                }
            }
        }
        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(muscleGroups, key = { it.id }) { group ->
                val isSelected = group.id == selectedGroupId
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .background(if (isSelected) ObsidianColors.Cyan.copy(alpha = 0.16f) else ObsidianColors.Surface2)
                        .border(
                            1.dp,
                            if (isSelected) ObsidianColors.Cyan else ObsidianColors.HairlineBorder,
                            RoundedCornerShape(10.dp),
                        )
                        .clickable { onSelectGroup(group.id) }
                        .padding(horizontal = 12.dp, vertical = 7.dp),
                ) {
                    Text(
                        text = group.name,
                        style = MaterialTheme.typography.labelMedium.copy(
                            color = if (isSelected) ObsidianColors.Cyan else ObsidianColors.TextSecondary,
                            fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                        ),
                    )
                }
            }
        }
    }
}

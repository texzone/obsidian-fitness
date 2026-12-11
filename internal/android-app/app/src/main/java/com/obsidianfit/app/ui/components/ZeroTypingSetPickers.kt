package com.obsidianfit.app.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoGraph
import androidx.compose.material.icons.rounded.DoneAll
import androidx.compose.material.icons.rounded.EmojiEvents
import androidx.compose.material.icons.rounded.Keyboard
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.obsidianfit.app.data.model.EffortFeel
import com.obsidianfit.app.data.model.ProgressionDirection
import com.obsidianfit.app.data.model.ProgressionSuggestion
import com.obsidianfit.app.data.model.WeightUnit
import com.obsidianfit.app.domain.ProgressionEngine
import com.obsidianfit.app.ui.theme.ObsidianColors
import com.obsidianfit.app.ui.theme.ObsidianTextStyles
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun WeightStepperSheetContent(
    setNumber: Int,
    initialWeightText: String,
    weightUnit: WeightUnit,
    isBodyweightExercise: Boolean,
    onWeightChanged: (String) -> Unit,
    onApplyToRemaining: (String) -> Unit,
    onDone: () -> Unit,
) {
    val haptics = LocalHapticFeedback.current
    var currentWeight by remember(setNumber, initialWeightText) {
        mutableDoubleStateOf(initialWeightText.toDoubleOrNull() ?: 0.0)
    }
    var showDirectInput by remember { mutableStateOf(false) }
    var manualText by remember(setNumber, initialWeightText) { mutableStateOf(initialWeightText) }

    val negSteps = if (weightUnit == WeightUnit.LB) listOf(-10.0, -5.0, -2.5) else listOf(-5.0, -2.5, -1.25)
    val posSteps = if (weightUnit == WeightUnit.LB) listOf(2.5, 5.0, 10.0) else listOf(1.25, 2.5, 5.0)

    fun setWeightValue(next: Double) {
        val clamped = next.coerceIn(0.0, 2000.0)
        currentWeight = clamped
        val formatted = if (clamped <= 0.0) "" else ProgressionEngine.formatWeight(clamped)
        manualText = formatted
        onWeightChanged(formatted)
    }

    val displayValue = when {
        currentWeight <= 0.0 && isBodyweightExercise -> "BW"
        currentWeight <= 0.0 -> "0"
        else -> ProgressionEngine.formatWeight(currentWeight)
    }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 20.dp)
            .padding(top = 12.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column {
                Text(
                    text = "SET $setNumber · WEIGHT STEPPER",
                    style = ObsidianTextStyles.eyebrow.copy(fontSize = 10.5.sp),
                )
                Text(
                    text = "Tap or hold buttons to dial plate load",
                    style = MaterialTheme.typography.bodyMedium.copy(fontSize = 12.sp),
                )
            }
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .background(if (showDirectInput) ObsidianColors.Cyan.copy(alpha = 0.16f) else ObsidianColors.Surface2)
                    .border(
                        1.dp,
                        if (showDirectInput) ObsidianColors.Cyan else ObsidianColors.HairlineBorder,
                        RoundedCornerShape(10.dp),
                    )
                    .clickable { showDirectInput = !showDirectInput }
                    .padding(horizontal = 10.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    imageVector = Icons.Rounded.Keyboard,
                    contentDescription = "Type weight",
                    tint = if (showDirectInput) ObsidianColors.Cyan else ObsidianColors.TextSecondary,
                    modifier = Modifier.size(15.dp),
                )
                Spacer(modifier = Modifier.width(5.dp))
                Text(
                    text = "Type",
                    style = ObsidianTextStyles.monoLabel.copy(
                        color = if (showDirectInput) ObsidianColors.Cyan else ObsidianColors.TextSecondary,
                    ),
                )
            }
        }

        // Hero numeric readout
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(16.dp))
                .background(ObsidianColors.Surface2)
                .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.45f), RoundedCornerShape(16.dp))
                .padding(vertical = 16.dp, horizontal = 18.dp),
            contentAlignment = Alignment.Center,
        ) {
            Row(
                verticalAlignment = Alignment.Bottom,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    text = displayValue,
                    style = ObsidianTextStyles.monoStatLarge.copy(
                        fontSize = 36.sp,
                        color = ObsidianColors.TextPrimary,
                    ),
                )
                if (!(currentWeight <= 0.0 && isBodyweightExercise)) {
                    Text(
                        text = weightUnit.symbol.uppercase(),
                        style = ObsidianTextStyles.monoLabel.copy(
                            color = ObsidianColors.Cyan,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Bold,
                        ),
                        modifier = Modifier.padding(bottom = 6.dp),
                    )
                }
            }
        }

        // Plate-aware steppers (hold to repeat!)
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            negSteps.forEach { delta ->
                RepeatableStepButton(
                    label = "-${ProgressionEngine.formatWeight(-delta)}",
                    accent = ObsidianColors.TextPrimary,
                    onStep = {
                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        setWeightValue(currentWeight + delta)
                    },
                    modifier = Modifier.weight(1f),
                )
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            posSteps.forEach { delta ->
                RepeatableStepButton(
                    label = "+${ProgressionEngine.formatWeight(delta)}",
                    accent = ObsidianColors.Cyan,
                    onStep = {
                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        setWeightValue(currentWeight + delta)
                    },
                    modifier = Modifier.weight(1f),
                )
            }
        }

        if (isBodyweightExercise) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(if (currentWeight == 0.0) ObsidianColors.Cyan.copy(alpha = 0.14f) else ObsidianColors.Surface2)
                    .border(
                        1.dp,
                        if (currentWeight == 0.0) ObsidianColors.Cyan else ObsidianColors.HairlineBorder,
                        RoundedCornerShape(12.dp),
                    )
                    .clickable {
                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        setWeightValue(0.0)
                    }
                    .padding(vertical = 9.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "Set to Bodyweight (BW / 0)",
                    style = MaterialTheme.typography.labelLarge.copy(
                        color = if (currentWeight == 0.0) ObsidianColors.Cyan else ObsidianColors.TextSecondary,
                    ),
                )
            }
        }

        if (showDirectInput) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(44.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(ObsidianColors.Surface2)
                    .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.55f), RoundedCornerShape(12.dp))
                    .padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                BasicTextField(
                    value = manualText,
                    onValueChange = { raw ->
                        val clean = raw.filter { it.isDigit() || it == '.' }.take(6)
                        manualText = clean
                        currentWeight = clean.toDoubleOrNull() ?: 0.0
                        onWeightChanged(clean)
                    },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                    textStyle = ObsidianTextStyles.monoStatMedium.copy(fontSize = 16.sp),
                    cursorBrush = SolidColor(ObsidianColors.Cyan),
                    modifier = Modifier.weight(1f),
                )
                Text(
                    text = weightUnit.symbol.uppercase(),
                    style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.Cyan),
                )
            }
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(
                modifier = Modifier
                    .weight(1.35f)
                    .height(48.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(ObsidianColors.Cyan.copy(alpha = 0.14f))
                    .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.55f), RoundedCornerShape(14.dp))
                    .clickable {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        val formatted = if (currentWeight <= 0.0) "" else ProgressionEngine.formatWeight(currentWeight)
                        onApplyToRemaining(formatted)
                        onDone()
                    }
                    .padding(horizontal = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.DoneAll,
                    contentDescription = null,
                    tint = ObsidianColors.Cyan,
                    modifier = Modifier.size(17.dp),
                )
                Spacer(modifier = Modifier.width(6.dp))
                Text(
                    text = "Apply to remaining sets",
                    style = MaterialTheme.typography.labelLarge.copy(
                        color = ObsidianColors.Cyan,
                        fontWeight = FontWeight.SemiBold,
                    ),
                    maxLines = 1,
                )
            }

            Box(
                modifier = Modifier
                    .weight(0.75f)
                    .height(48.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(ObsidianColors.Cyan)
                    .clickable(onClick = onDone),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "Done",
                    style = MaterialTheme.typography.titleMedium.copy(
                        color = Color(0xFF041016),
                        fontWeight = FontWeight.Bold,
                    ),
                )
            }
        }
    }
}

@Composable
private fun RepeatableStepButton(
    label: String,
    accent: Color,
    onStep: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val scope = rememberCoroutineScope()
    val latestOnStep by rememberUpdatedState(onStep)

    Box(
        modifier = modifier
            .height(48.dp)
            .clip(RoundedCornerShape(13.dp))
            .background(ObsidianColors.Surface2)
            .border(
                1.dp,
                if (accent == ObsidianColors.Cyan) ObsidianColors.Cyan.copy(alpha = 0.4f) else ObsidianColors.HairlineBorder,
                RoundedCornerShape(13.dp),
            )
            .pointerInput(Unit) {
                detectTapGestures(
                    onPress = {
                        latestOnStep()
                        val repeatJob = scope.launch {
                            delay(340L)
                            while (true) {
                                latestOnStep()
                                delay(110L)
                            }
                        }
                        try {
                            tryAwaitRelease()
                        } finally {
                            repeatJob.cancel()
                        }
                    }
                )
            },
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = label,
            style = ObsidianTextStyles.monoStatMedium.copy(
                fontSize = 15.sp,
                color = accent,
                fontWeight = FontWeight.Bold,
            ),
        )
    }
}

@Composable
fun RepPickerSheetContent(
    setNumber: Int,
    initialRepsText: String,
    targetRepRange: String,
    onSelectReps: (String) -> Unit,
    onDone: () -> Unit,
) {
    val haptics = LocalHapticFeedback.current
    val (minTarget, maxTarget) = remember(targetRepRange) {
        ProgressionEngine().parseRepRange(targetRepRange)
    }
    var selectedText by remember(setNumber, initialRepsText) { mutableStateOf(initialRepsText) }
    var showDirectInput by remember { mutableStateOf(false) }

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 20.dp)
            .padding(top = 12.dp, bottom = 28.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column {
                Text(
                    text = "SET $setNumber · REP PICKER",
                    style = ObsidianTextStyles.eyebrow.copy(fontSize = 10.5.sp),
                )
                Text(
                    text = "Target $targetRepRange reps highlighted in cyan",
                    style = MaterialTheme.typography.bodyMedium.copy(fontSize = 12.sp),
                )
            }
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .background(if (showDirectInput) ObsidianColors.Cyan.copy(alpha = 0.16f) else ObsidianColors.Surface2)
                    .border(
                        1.dp,
                        if (showDirectInput) ObsidianColors.Cyan else ObsidianColors.HairlineBorder,
                        RoundedCornerShape(10.dp),
                    )
                    .clickable { showDirectInput = !showDirectInput }
                    .padding(horizontal = 10.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    imageVector = Icons.Rounded.Keyboard,
                    contentDescription = "Type reps",
                    tint = if (showDirectInput) ObsidianColors.Cyan else ObsidianColors.TextSecondary,
                    modifier = Modifier.size(15.dp),
                )
                Spacer(modifier = Modifier.width(5.dp))
                Text(
                    text = "Type",
                    style = ObsidianTextStyles.monoLabel.copy(
                        color = if (showDirectInput) ObsidianColors.Cyan else ObsidianColors.TextSecondary,
                    ),
                )
            }
        }

        // 5x4 tap grid (1..20)
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            for (rowIdx in 0 until 4) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    for (colIdx in 1..5) {
                        val rep = rowIdx * 5 + colIdx
                        val inTargetBand = rep in minTarget..maxTarget
                        val isSelected = selectedText.toIntOrNull() == rep
                        val bg = when {
                            isSelected -> ObsidianColors.Cyan
                            inTargetBand -> ObsidianColors.Cyan.copy(alpha = 0.16f)
                            else -> ObsidianColors.Surface2
                        }
                        val border = when {
                            isSelected -> ObsidianColors.Cyan
                            inTargetBand -> ObsidianColors.Cyan.copy(alpha = 0.65f)
                            else -> ObsidianColors.HairlineBorder
                        }
                        val fg = when {
                            isSelected -> Color(0xFF041016)
                            inTargetBand -> ObsidianColors.Cyan
                            else -> ObsidianColors.TextPrimary
                        }
                        Box(
                            modifier = Modifier
                                .weight(1f)
                                .height(46.dp)
                                .clip(RoundedCornerShape(12.dp))
                                .background(bg)
                                .border(1.dp, border, RoundedCornerShape(12.dp))
                                .clickable {
                                    haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                    val repStr = rep.toString()
                                    selectedText = repStr
                                    onSelectReps(repStr)
                                    onDone()
                                },
                            contentAlignment = Alignment.Center,
                        ) {
                            Text(
                                text = "$rep",
                                style = ObsidianTextStyles.monoStatMedium.copy(
                                    fontSize = 15.sp,
                                    color = fg,
                                    fontWeight = if (isSelected || inTargetBand) FontWeight.Bold else FontWeight.Medium,
                                ),
                            )
                        }
                    }
                }
            }
        }

        if (showDirectInput) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(44.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(ObsidianColors.Surface2)
                    .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.55f), RoundedCornerShape(12.dp))
                    .padding(horizontal = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                BasicTextField(
                    value = selectedText,
                    onValueChange = { raw ->
                        val clean = raw.filter { it.isDigit() }.take(3)
                        selectedText = clean
                        onSelectReps(clean)
                    },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    textStyle = ObsidianTextStyles.monoStatMedium.copy(
                        fontSize = 16.sp,
                        textAlign = TextAlign.Start,
                    ),
                    cursorBrush = SolidColor(ObsidianColors.Cyan),
                    modifier = Modifier.weight(1f),
                )
                Text(
                    text = "REPS",
                    style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.Cyan),
                )
            }
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(44.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(ObsidianColors.Cyan)
                    .clickable(onClick = onDone),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "Apply",
                    style = MaterialTheme.typography.titleMedium.copy(
                        color = Color(0xFF041016),
                        fontWeight = FontWeight.Bold,
                    ),
                )
            }
        }
    }
}

@Composable
fun EffortFeelStrip(
    selected: EffortFeel?,
    onSelect: (EffortFeel?) -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(7.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "EFFORT FEEL (OPTIONAL)",
                style = ObsidianTextStyles.monoLabel.copy(
                    fontSize = 9.5.sp,
                    color = ObsidianColors.TextTertiary,
                ),
                maxLines = 1,
            )
            if (selected != null) {
                Text(
                    text = if (selected == EffortFeel.HEAVY) "Holds weight next time" else "Guides progression",
                    style = ObsidianTextStyles.monoLabel.copy(
                        fontSize = 9.5.sp,
                        color = ObsidianColors.Cyan.copy(alpha = 0.85f),
                    ),
                    maxLines = 1,
                )
            }
        }
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            EffortFeel.entries.forEach { feel ->
                val isSelected = selected == feel
                val accent = when (feel) {
                    EffortFeel.EASY -> ObsidianColors.Emerald
                    EffortFeel.ON_TARGET -> ObsidianColors.Cyan
                    EffortFeel.HEAVY -> ObsidianColors.Amber
                }
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(11.dp))
                        .background(if (isSelected) accent.copy(alpha = 0.16f) else ObsidianColors.Surface2)
                        .border(
                            1.dp,
                            if (isSelected) accent.copy(alpha = 0.7f) else ObsidianColors.HairlineBorder,
                            RoundedCornerShape(11.dp),
                        )
                        .clickable { onSelect(if (isSelected) null else feel) }
                        .padding(vertical = 8.dp, horizontal = 6.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = feel.label,
                        style = MaterialTheme.typography.labelMedium.copy(
                            color = if (isSelected) accent else ObsidianColors.TextSecondary,
                            fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                            fontSize = 11.5.sp,
                        ),
                        maxLines = 1,
                    )
                }
            }
        }
    }
}

@Composable
fun ProgressionNudgeBanner(
    suggestion: ProgressionSuggestion,
    modifier: Modifier = Modifier,
) {
    val accent = when {
        suggestion.direction == ProgressionDirection.LEVEL_UP -> ObsidianColors.Emerald
        suggestion.isPr -> ObsidianColors.Amber
        else -> ObsidianColors.Cyan
    }
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(accent.copy(alpha = 0.12f))
            .border(1.dp, accent.copy(alpha = 0.55f), RoundedCornerShape(14.dp))
            .padding(horizontal = 13.dp, vertical = 11.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = if (suggestion.isPr) Icons.Rounded.EmojiEvents else Icons.Rounded.AutoGraph,
                    contentDescription = null,
                    tint = accent,
                    modifier = Modifier.size(16.dp),
                )
                Spacer(modifier = Modifier.width(6.dp))
                Text(
                    text = suggestion.headline,
                    style = MaterialTheme.typography.labelLarge.copy(
                        color = accent,
                        fontWeight = FontWeight.Bold,
                    ),
                )
            }
            if (suggestion.isPr && !suggestion.prBadgeText.isNullOrBlank()) {
                ObsidianPill(
                    text = suggestion.prBadgeText,
                    accentColor = ObsidianColors.Amber,
                    filled = true,
                )
            }
        }
        Text(
            text = suggestion.detail,
            style = MaterialTheme.typography.bodyMedium.copy(
                fontSize = 12.sp,
                color = ObsidianColors.TextPrimary.copy(alpha = 0.88f),
            ),
        )
    }
}

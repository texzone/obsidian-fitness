package com.obsidianfit.app.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ViewList
import androidx.compose.material.icons.rounded.Block
import androidx.compose.material.icons.rounded.CloudSync
import androidx.compose.material.icons.rounded.FitnessCenter
import androidx.compose.material.icons.rounded.LocalFireDepartment
import androidx.compose.material.icons.rounded.PushPin
import androidx.compose.material.icons.rounded.Star
import androidx.compose.material.icons.rounded.ThumbDown
import androidx.compose.material.icons.rounded.Timer
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleRecoveryStatus
import com.obsidianfit.app.data.model.RecoveryState
import com.obsidianfit.app.ui.theme.ObsidianColors
import com.obsidianfit.app.ui.theme.ObsidianTextStyles

enum class ObsidianTab(val label: String, val icon: ImageVector) {
    TODAY("Today", Icons.Rounded.LocalFireDepartment),
    WORKOUT("Workout", Icons.Rounded.FitnessCenter),
    LIBRARY("Library", Icons.AutoMirrored.Rounded.ViewList),
    UPDATES("Updates", Icons.Rounded.CloudSync),
}

@Composable
fun ObsidianCard(
    modifier: Modifier = Modifier,
    cornerRadius: Dp = 20.dp,
    accentGlow: Boolean = false,
    contentPadding: Dp = 18.dp,
    content: @Composable ColumnScope.() -> Unit,
) {
    val borderBrush = if (accentGlow) {
        Brush.verticalGradient(
            listOf(
                ObsidianColors.Cyan.copy(alpha = 0.55f),
                ObsidianColors.HairlineBorder,
            )
        )
    } else {
        Brush.verticalGradient(
            listOf(ObsidianColors.HairlineHighlight.copy(alpha = 0.7f), ObsidianColors.HairlineBorder)
        )
    }
    val bgBrush = if (accentGlow) {
        Brush.verticalGradient(
            listOf(Color(0xFF121C29), ObsidianColors.Surface1)
        )
    } else {
        Brush.verticalGradient(
            listOf(ObsidianColors.Surface1, Color(0xFF0C1018))
        )
    }

    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(cornerRadius))
            .background(bgBrush)
            .border(1.dp, borderBrush, RoundedCornerShape(cornerRadius))
            .padding(contentPadding),
        content = content,
    )
}

@Composable
fun ObsidianPill(
    text: String,
    accentColor: Color = ObsidianColors.Cyan,
    filled: Boolean = false,
    modifier: Modifier = Modifier,
) {
    val bg = if (filled) accentColor.copy(alpha = 0.16f) else ObsidianColors.Surface2
    val border = if (filled) accentColor.copy(alpha = 0.5f) else ObsidianColors.HairlineBorder
    val fg = if (filled) accentColor else ObsidianColors.TextSecondary

    Box(
        modifier = modifier
            .clip(RoundedCornerShape(999.dp))
            .background(bg)
            .border(1.dp, border, RoundedCornerShape(999.dp))
            .padding(horizontal = 10.dp, vertical = 4.5.dp),
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelMedium.copy(
                color = fg,
                fontWeight = FontWeight.SemiBold,
                fontSize = 11.sp,
            ),
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
fun RecoveryRingChip(
    status: MuscleRecoveryStatus,
    modifier: Modifier = Modifier,
    selected: Boolean = false,
    onClick: (() -> Unit)? = null,
) {
    val ringColor = when (status.state) {
        RecoveryState.FRESH -> ObsidianColors.Cyan
        RecoveryState.RECOVERING -> ObsidianColors.Amber
        RecoveryState.FATIGUED -> ObsidianColors.Rose
    }
    val progress = when (status.state) {
        RecoveryState.FRESH -> 1.0f
        RecoveryState.RECOVERING -> 0.65f
        RecoveryState.FATIGUED -> 0.28f
    }

    val compactRecency = when {
        status.hoursSinceLastTrained == null -> "NEW"
        status.hoursSinceLastTrained < 24 -> "<1d"
        else -> "${status.hoursSinceLastTrained / 24}d"
    }

    Column(
        modifier = modifier
            .width(88.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(if (selected) ObsidianColors.Cyan.copy(alpha = 0.14f) else ObsidianColors.Surface1)
            .border(
                1.dp,
                if (selected) ObsidianColors.Cyan.copy(alpha = 0.75f) else ObsidianColors.HairlineBorder,
                RoundedCornerShape(16.dp),
            )
            .then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier)
            .padding(horizontal = 8.dp, vertical = 10.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier.size(44.dp),
            contentAlignment = Alignment.Center,
        ) {
            Canvas(modifier = Modifier.size(44.dp)) {
                drawArc(
                    color = ObsidianColors.HairlineBorder,
                    startAngle = -90f,
                    sweepAngle = 360f,
                    useCenter = false,
                    style = Stroke(width = 3.2.dp.toPx(), cap = StrokeCap.Round),
                )
                drawArc(
                    color = ringColor,
                    startAngle = -90f,
                    sweepAngle = 360f * progress,
                    useCenter = false,
                    style = Stroke(width = 3.2.dp.toPx(), cap = StrokeCap.Round),
                )
            }
            Text(
                text = compactRecency,
                style = ObsidianTextStyles.monoLabel.copy(
                    fontSize = 10.sp,
                    color = ringColor,
                    fontWeight = FontWeight.Bold,
                ),
                maxLines = 1,
            )
        }
        Spacer(modifier = Modifier.height(7.dp))
        Text(
            text = status.muscleGroup.name.substringBefore(" &"),
            style = MaterialTheme.typography.labelMedium.copy(
                color = ObsidianColors.TextPrimary,
                fontSize = 11.sp,
                fontWeight = FontWeight.SemiBold,
            ),
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        Text(
            text = status.state.label,
            style = ObsidianTextStyles.monoLabel.copy(
                fontSize = 9.sp,
                color = ObsidianColors.TextTertiary,
            ),
        )
    }
}

@Composable
fun PreferenceActionStrip(
    current: ExercisePreference,
    onSelect: (ExercisePreference) -> Unit,
    modifier: Modifier = Modifier,
) {
    Row(
        modifier = modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        PrefChipButton(
            label = "Require",
            icon = Icons.Rounded.PushPin,
            selected = current == ExercisePreference.REQUIRED,
            activeColor = ObsidianColors.Cyan,
            onClick = {
                onSelect(if (current == ExercisePreference.REQUIRED) ExercisePreference.NEUTRAL else ExercisePreference.REQUIRED)
            },
            modifier = Modifier.weight(1f),
        )
        PrefChipButton(
            label = "Favorite",
            icon = Icons.Rounded.Star,
            selected = current == ExercisePreference.FAVORITE,
            activeColor = ObsidianColors.Amber,
            onClick = {
                onSelect(if (current == ExercisePreference.FAVORITE) ExercisePreference.NEUTRAL else ExercisePreference.FAVORITE)
            },
            modifier = Modifier.weight(1f),
        )
        PrefChipButton(
            label = "Dislike",
            icon = Icons.Rounded.ThumbDown,
            selected = current == ExercisePreference.DISLIKED,
            activeColor = Color(0xFFFB923C),
            onClick = {
                onSelect(if (current == ExercisePreference.DISLIKED) ExercisePreference.NEUTRAL else ExercisePreference.DISLIKED)
            },
            modifier = Modifier.weight(1f),
        )
        PrefChipButton(
            label = "Ban",
            icon = Icons.Rounded.Block,
            selected = current == ExercisePreference.BANNED,
            activeColor = ObsidianColors.Rose,
            onClick = {
                onSelect(if (current == ExercisePreference.BANNED) ExercisePreference.NEUTRAL else ExercisePreference.BANNED)
            },
            modifier = Modifier.weight(1f),
        )
    }
}

@Composable
private fun PrefChipButton(
    label: String,
    icon: ImageVector,
    selected: Boolean,
    activeColor: Color,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val bg = if (selected) activeColor.copy(alpha = 0.16f) else ObsidianColors.Surface2
    val border = if (selected) activeColor.copy(alpha = 0.7f) else ObsidianColors.HairlineBorder
    val tint = if (selected) activeColor else ObsidianColors.TextSecondary

    Column(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(bg)
            .border(1.dp, border, RoundedCornerShape(12.dp))
            .clickable(onClick = onClick)
            .padding(vertical = 8.dp, horizontal = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = label,
            tint = tint,
            modifier = Modifier.size(16.dp),
        )
        Spacer(modifier = Modifier.height(3.dp))
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium.copy(
                color = tint,
                fontSize = 10.5.sp,
                fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
            ),
            maxLines = 1,
        )
    }
}

@Composable
fun RestTimerBar(
    remainingSeconds: Int,
    totalSeconds: Int,
    onAdd15s: () -> Unit,
    onSkip: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val fraction = if (totalSeconds > 0) (remainingSeconds.toFloat() / totalSeconds).coerceIn(0f, 1f) else 0f
    val mins = remainingSeconds / 60
    val secs = remainingSeconds % 60
    val formatted = "%d:%02d".format(mins, secs)

    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(Color(0xFF0E1D27))
            .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.55f), RoundedCornerShape(16.dp))
            .padding(horizontal = 14.dp, vertical = 11.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = Icons.Rounded.Timer,
                    contentDescription = null,
                    tint = ObsidianColors.Cyan,
                    modifier = Modifier.size(18.dp),
                )
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = "REST TIMER",
                    style = ObsidianTextStyles.eyebrow.copy(fontSize = 10.5.sp),
                )
                Spacer(modifier = Modifier.width(10.dp))
                Text(
                    text = formatted,
                    style = ObsidianTextStyles.monoStatMedium.copy(color = ObsidianColors.Cyan),
                )
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(8.dp))
                        .background(ObsidianColors.Surface2)
                        .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(8.dp))
                        .clickable(onClick = onAdd15s)
                        .padding(horizontal = 10.dp, vertical = 5.dp),
                ) {
                    Text(
                        text = "+15s",
                        style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.TextPrimary),
                    )
                }
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(8.dp))
                        .background(ObsidianColors.Cyan.copy(alpha = 0.16f))
                        .clickable(onClick = onSkip)
                        .padding(horizontal = 10.dp, vertical = 5.dp),
                ) {
                    Text(
                        text = "Skip",
                        style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.Cyan),
                    )
                }
            }
        }
        Spacer(modifier = Modifier.height(8.dp))
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(4.dp)
                .clip(RoundedCornerShape(999.dp))
                .background(ObsidianColors.HairlineBorder),
        ) {
            Box(
                modifier = Modifier
                    .fillMaxWidth(fraction)
                    .height(4.dp)
                    .clip(RoundedCornerShape(999.dp))
                    .background(ObsidianColors.Cyan),
            )
        }
    }
}

@Composable
fun ObsidianBottomNavBar(
    selectedTab: ObsidianTab,
    hasActiveSession: Boolean,
    onSelectTab: (ObsidianTab) -> Unit,
    modifier: Modifier = Modifier,
) {
    Box(
        modifier = modifier
            .fillMaxWidth()
            .background(
                Brush.verticalGradient(
                    listOf(Color.Transparent, ObsidianColors.Canvas.copy(alpha = 0.96f), ObsidianColors.Canvas)
                )
            )
            .navigationBarsPadding()
            .padding(horizontal = 16.dp, vertical = 10.dp),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(22.dp))
                .background(Color(0xF010151F))
                .border(
                    1.dp,
                    Brush.verticalGradient(listOf(ObsidianColors.HairlineHighlight, ObsidianColors.HairlineBorder)),
                    RoundedCornerShape(22.dp),
                )
                .padding(horizontal = 8.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.SpaceEvenly,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            ObsidianTab.entries.forEach { tab ->
                val selected = tab == selectedTab
                val tint = if (selected) ObsidianColors.Cyan else ObsidianColors.TextSecondary
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(15.dp))
                        .background(if (selected) ObsidianColors.Cyan.copy(alpha = 0.12f) else Color.Transparent)
                        .clickable { onSelectTab(tab) }
                        .padding(vertical = 7.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Box {
                        Icon(
                            imageVector = tab.icon,
                            contentDescription = tab.label,
                            tint = tint,
                            modifier = Modifier.size(21.dp),
                        )
                        if (tab == ObsidianTab.WORKOUT && hasActiveSession) {
                            Box(
                                modifier = Modifier
                                    .size(7.dp)
                                    .align(Alignment.TopEnd)
                                    .clip(CircleShape)
                                    .background(ObsidianColors.Emerald),
                            )
                        }
                    }
                    Spacer(modifier = Modifier.height(3.dp))
                    Text(
                        text = tab.label,
                        style = MaterialTheme.typography.labelMedium.copy(
                            color = tint,
                            fontSize = 10.5.sp,
                            fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
                        ),
                    )
                }
            }
        }
    }
}

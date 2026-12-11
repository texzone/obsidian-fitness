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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CloudDownload
import androidx.compose.material.icons.rounded.FolderZip
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.Key
import androidx.compose.material.icons.rounded.Link
import androidx.compose.material.icons.rounded.SystemUpdate
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.obsidianfit.app.BuildConfig
import com.obsidianfit.app.data.model.AppSettings
import com.obsidianfit.app.data.model.WeeklyCadence
import com.obsidianfit.app.data.model.WeightUnit
import com.obsidianfit.app.data.model.WorkoutHistorySummary
import com.obsidianfit.app.data.sync.CatalogSyncEngine
import com.obsidianfit.app.ui.components.ObsidianCard
import com.obsidianfit.app.ui.components.ObsidianPill
import com.obsidianfit.app.ui.theme.ObsidianColors
import com.obsidianfit.app.ui.theme.ObsidianTextStyles
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun UpdatesHistoryScreen(
    settings: AppSettings,
    totalExercises: Int,
    syncedVideosCount: Int,
    history: List<WorkoutHistorySummary>,
    isSyncing: Boolean,
    syncStatusBanner: String?,
    onSaveSyncConfig: (url: String, token: String) -> Unit,
    onCheckForUpdates: (url: String, token: String) -> Unit,
    onImportZipClicked: () -> Unit,
    onInstallAppUpdate: () -> Unit,
    onSelectWeightUnit: (WeightUnit) -> Unit,
    onSelectRestOverride: (Int) -> Unit,
    onSelectCadence: (WeeklyCadence) -> Unit,
    modifier: Modifier = Modifier,
) {
    var urlInput by remember(settings.syncManifestUrl) { mutableStateOf(settings.syncManifestUrl) }
    var tokenInput by remember(settings.syncAccessToken) { mutableStateOf(settings.syncAccessToken) }
    var showToken by remember { mutableStateOf(false) }

    val resolvedPreview = remember(urlInput, tokenInput) {
        CatalogSyncEngine.resolveSyncInput(urlInput, tokenInput)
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
            contentPadding = PaddingValues(start = 18.dp, end = 18.dp, top = 14.dp, bottom = 112.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(text = "LIVE SYNC & LOGS", style = ObsidianTextStyles.eyebrow)
                    Text(text = "Updates & History", style = MaterialTheme.typography.headlineLarge)
                }
            }

            // Optional App APK Update Banner
            val appUpdate = settings.availableAppUpdate
            if (appUpdate != null && appUpdate.latestVersionCode > BuildConfig.VERSION_CODE) {
                item {
                    ObsidianCard(accentGlow = true, contentPadding = 16.dp) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween,
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "APP UPDATE AVAILABLE",
                                    style = ObsidianTextStyles.eyebrow,
                                )
                                Text(
                                    text = "Obsidian Fit v${appUpdate.latestVersionName}",
                                    style = MaterialTheme.typography.titleLarge,
                                )
                                if (appUpdate.notes.isNotBlank()) {
                                    Text(
                                        text = appUpdate.notes,
                                        style = MaterialTheme.typography.bodyMedium,
                                    )
                                }
                            }
                            Spacer(modifier = Modifier.width(12.dp))
                            Row(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(ObsidianColors.Cyan)
                                    .clickable(onClick = onInstallAppUpdate)
                                    .padding(horizontal = 14.dp, vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Icon(
                                    imageVector = Icons.Rounded.SystemUpdate,
                                    contentDescription = null,
                                    tint = Color(0xFF041016),
                                    modifier = Modifier.size(16.dp),
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(
                                    text = "Install",
                                    style = MaterialTheme.typography.labelLarge.copy(color = Color(0xFF041016)),
                                )
                            }
                        }
                    }
                }
            }

            // GitHub Live Sync & Catalog Card
            item {
                ObsidianCard(accentGlow = true, contentPadding = 18.dp) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(text = "GITHUB LIVE SYNC", style = ObsidianTextStyles.eyebrow)
                        ObsidianPill(
                            text = "v${settings.catalogVersionLabel}",
                            accentColor = ObsidianColors.Cyan,
                            filled = true,
                        )
                    }

                    Spacer(modifier = Modifier.height(10.dp))

                    // Stats Row
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        SyncStatTile(label = "EXERCISES", value = "$totalExercises", modifier = Modifier.weight(1f))
                        SyncStatTile(label = "3D LOOPS", value = "$syncedVideosCount", modifier = Modifier.weight(1f))
                        SyncStatTile(
                            label = "APP",
                            value = BuildConfig.VERSION_NAME.substringBefore('-'),
                            modifier = Modifier.weight(1f),
                        )
                    }

                    Spacer(modifier = Modifier.height(14.dp))

                    Text(
                        text = "GitHub Repo or Sync Base URL",
                        style = MaterialTheme.typography.labelLarge,
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "Paste owner/repo (resolves to raw.githubusercontent.com/owner/repo/main/) or any full https:// URL including GitHub Pages. No token needed for public repos.",
                        style = MaterialTheme.typography.bodyMedium.copy(fontSize = 12.sp),
                    )
                    Spacer(modifier = Modifier.height(8.dp))

                    ObsidianTextInput(
                        value = urlInput,
                        placeholder = "texzone/obsidian-fitness",
                        icon = Icons.Rounded.Link,
                        onValueChange = { urlInput = it },
                    )

                    if (resolvedPreview.isNotBlank()) {
                        Spacer(modifier = Modifier.height(6.dp))
                        Text(
                            text = "Manifest: $resolvedPreview",
                            style = ObsidianTextStyles.monoLabel.copy(
                                color = ObsidianColors.Cyan.copy(alpha = 0.85f),
                                fontSize = 10.sp,
                                lineHeight = 14.sp,
                            ),
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }

                    Spacer(modifier = Modifier.height(12.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "Read-Only GitHub Token (Optional)",
                            style = MaterialTheme.typography.labelLarge,
                        )
                        Text(
                            text = if (showToken) "Hide" else "Show",
                            style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.Cyan),
                            modifier = Modifier.clickable { showToken = !showToken },
                        )
                    }
                    Spacer(modifier = Modifier.height(6.dp))
                    ObsidianTextInput(
                        value = tokenInput,
                        placeholder = "github_pat_... (only needed for private repo)",
                        icon = Icons.Rounded.Key,
                        isSecret = !showToken,
                        onValueChange = { tokenInput = it },
                    )

                    Spacer(modifier = Modifier.height(14.dp))

                    // Primary Check for Updates + Offline Import ZIP buttons side-by-side
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                    ) {
                        Row(
                            modifier = Modifier
                                .weight(1.25f)
                                .height(46.dp)
                                .clip(RoundedCornerShape(13.dp))
                                .background(ObsidianColors.Cyan)
                                .clickable(enabled = !isSyncing) {
                                    onSaveSyncConfig(urlInput, tokenInput)
                                    onCheckForUpdates(urlInput, tokenInput)
                                }
                                .padding(horizontal = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.Center,
                        ) {
                            if (isSyncing) {
                                CircularProgressIndicator(
                                    color = Color(0xFF041016),
                                    strokeWidth = 2.dp,
                                    modifier = Modifier.size(16.dp),
                                )
                            } else {
                                Icon(
                                    imageVector = Icons.Rounded.CloudDownload,
                                    contentDescription = null,
                                    tint = Color(0xFF041016),
                                    modifier = Modifier.size(18.dp),
                                )
                            }
                            Spacer(modifier = Modifier.width(7.dp))
                            Text(
                                text = if (isSyncing) "Syncing..." else "Check Updates",
                                style = MaterialTheme.typography.labelLarge.copy(
                                    color = Color(0xFF041016),
                                    fontWeight = FontWeight.Bold,
                                ),
                            )
                        }

                        Row(
                            modifier = Modifier
                                .weight(1f)
                                .height(46.dp)
                                .clip(RoundedCornerShape(13.dp))
                                .background(ObsidianColors.Surface2)
                                .border(1.dp, ObsidianColors.HairlineHighlight, RoundedCornerShape(13.dp))
                                .clickable(enabled = !isSyncing, onClick = onImportZipClicked)
                                .padding(horizontal = 12.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.FolderZip,
                                contentDescription = null,
                                tint = ObsidianColors.TextPrimary,
                                modifier = Modifier.size(17.dp),
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = "Import ZIP",
                                style = MaterialTheme.typography.labelLarge,
                            )
                        }
                    }

                    val statusText = syncStatusBanner ?: settings.lastSyncNotes
                    if (statusText.isNotBlank()) {
                        Spacer(modifier = Modifier.height(10.dp))
                        Text(
                            text = statusText,
                            style = ObsidianTextStyles.monoLabel.copy(
                                color = ObsidianColors.TextSecondary,
                                fontSize = 10.5.sp,
                            ),
                        )
                    }
                }
            }

            // Training Preferences Card
            item {
                ObsidianCard(contentPadding = 18.dp) {
                    Text(text = "TRAINING PREFERENCES", style = ObsidianTextStyles.eyebrow)
                    Spacer(modifier = Modifier.height(14.dp))

                    // Weight Unit
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("Weight Unit", style = MaterialTheme.typography.titleMedium)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            WeightUnit.entries.forEach { unit ->
                                SegmentedChoice(
                                    label = unit.symbol.uppercase(),
                                    selected = settings.weightUnit == unit,
                                    onClick = { onSelectWeightUnit(unit) },
                                )
                            }
                        }
                    }

                    Spacer(modifier = Modifier.height(14.dp))

                    // Rest Timer Override
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text("Rest Timer", style = MaterialTheme.typography.titleMedium)
                        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf(0 to "Auto", 60 to "60s", 90 to "90s", 120 to "2m").forEach { (sec, label) ->
                                SegmentedChoice(
                                    label = label,
                                    selected = settings.restTimerOverrideSeconds == sec,
                                    onClick = { onSelectRestOverride(sec) },
                                )
                            }
                        }
                    }

                    Spacer(modifier = Modifier.height(14.dp))

                    // Weekly Cadence
                    Text("Weekly Cadence", style = MaterialTheme.typography.titleMedium)
                    Spacer(modifier = Modifier.height(8.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        WeeklyCadence.entries.forEach { cadence ->
                            val selected = settings.weeklyCadence == cadence
                            Column(
                                modifier = Modifier
                                    .weight(1f)
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(if (selected) ObsidianColors.Cyan.copy(alpha = 0.14f) else ObsidianColors.Surface2)
                                    .border(
                                        1.dp,
                                        if (selected) ObsidianColors.Cyan else ObsidianColors.HairlineBorder,
                                        RoundedCornerShape(12.dp),
                                    )
                                    .clickable { onSelectCadence(cadence) }
                                    .padding(11.dp),
                            ) {
                                Text(
                                    text = cadence.label,
                                    style = MaterialTheme.typography.labelLarge.copy(
                                        color = if (selected) ObsidianColors.Cyan else ObsidianColors.TextPrimary,
                                    ),
                                )
                                Spacer(modifier = Modifier.height(2.dp))
                                Text(
                                    text = cadence.subtitle,
                                    style = MaterialTheme.typography.bodyMedium.copy(fontSize = 11.sp, lineHeight = 15.sp),
                                )
                            }
                        }
                    }
                }
            }

            // Recent Workout History Section
            item {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = "RECENT WORKOUTS",
                        style = ObsidianTextStyles.eyebrow.copy(color = ObsidianColors.TextSecondary),
                    )
                    Text(
                        text = "${history.size} logged",
                        style = ObsidianTextStyles.monoLabel,
                    )
                }
            }

            if (history.isEmpty()) {
                item {
                    ObsidianCard(contentPadding = 18.dp) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Icon(
                                imageVector = Icons.Rounded.History,
                                contentDescription = null,
                                tint = ObsidianColors.TextTertiary,
                                modifier = Modifier.size(22.dp),
                            )
                            Spacer(modifier = Modifier.width(12.dp))
                            Text(
                                text = "Complete your first session to start tracking volume, progressive overload, and automatic 72-hour muscle recovery.",
                                style = MaterialTheme.typography.bodyMedium,
                            )
                        }
                    }
                }
            } else {
                items(history, key = { it.sessionId }) { session ->
                    HistoryCard(session = session, weightUnit = settings.weightUnit)
                }
            }
        }
    }
}

@Composable
private fun SyncStatTile(label: String, value: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(ObsidianColors.Surface2)
            .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(12.dp))
            .padding(vertical = 10.dp, horizontal = 8.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(text = value, style = ObsidianTextStyles.monoStatMedium.copy(color = ObsidianColors.Cyan))
        Spacer(modifier = Modifier.height(2.dp))
        Text(text = label, style = ObsidianTextStyles.monoLabel.copy(fontSize = 9.sp))
    }
}

@Composable
private fun ObsidianTextInput(
    value: String,
    placeholder: String,
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    isSecret: Boolean = false,
    onValueChange: (String) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .height(44.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(ObsidianColors.Surface2)
            .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(12.dp))
            .padding(horizontal = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = ObsidianColors.TextSecondary,
            modifier = Modifier.size(16.dp),
        )
        Spacer(modifier = Modifier.width(10.dp))
        Box(modifier = Modifier.weight(1f)) {
            if (value.isEmpty()) {
                Text(
                    text = placeholder,
                    style = ObsidianTextStyles.monoLabel.copy(
                        color = ObsidianColors.TextTertiary,
                        fontSize = 12.sp,
                    ),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            BasicTextField(
                value = value,
                onValueChange = onValueChange,
                singleLine = true,
                visualTransformation = if (isSecret) PasswordVisualTransformation() else VisualTransformation.None,
                textStyle = ObsidianTextStyles.monoLabel.copy(
                    color = ObsidianColors.TextPrimary,
                    fontSize = 12.sp,
                ),
                cursorBrush = SolidColor(ObsidianColors.Cyan),
                modifier = Modifier.fillMaxWidth(),
            )
        }
    }
}

@Composable
private fun SegmentedChoice(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
) {
    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(10.dp))
            .background(if (selected) ObsidianColors.Cyan.copy(alpha = 0.16f) else ObsidianColors.Surface2)
            .border(
                1.dp,
                if (selected) ObsidianColors.Cyan else ObsidianColors.HairlineBorder,
                RoundedCornerShape(10.dp),
            )
            .clickable(onClick = onClick)
            .padding(horizontal = 11.dp, vertical = 6.dp),
    ) {
        Text(
            text = label,
            style = ObsidianTextStyles.monoLabel.copy(
                color = if (selected) ObsidianColors.Cyan else ObsidianColors.TextSecondary,
                fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
            ),
        )
    }
}

@Composable
private fun HistoryCard(
    session: WorkoutHistorySummary,
    weightUnit: WeightUnit,
) {
    val dateStr = remember(session.completedAtMillis) {
        SimpleDateFormat("EEE, MMM d", Locale.US).format(Date(session.completedAtMillis))
    }
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(ObsidianColors.Surface1)
            .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(16.dp))
            .padding(14.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = dateStr.uppercase(),
                style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.Cyan, fontSize = 10.sp),
            )
            Spacer(modifier = Modifier.height(3.dp))
            Text(text = session.splitName, style = MaterialTheme.typography.titleMedium)
            Spacer(modifier = Modifier.height(2.dp))
            Text(
                text = "${session.totalExercises} exercises · ${session.totalSets} sets",
                style = MaterialTheme.typography.bodyMedium.copy(fontSize = 12.sp),
            )
        }
        Column(horizontalAlignment = Alignment.End) {
            Text(
                text = "${session.totalVolume.toInt()}",
                style = ObsidianTextStyles.monoStatMedium.copy(color = ObsidianColors.TextPrimary),
            )
            Text(
                text = "${weightUnit.symbol.uppercase()} VOL",
                style = ObsidianTextStyles.monoLabel.copy(fontSize = 9.5.sp),
            )
        }
    }
}

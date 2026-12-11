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
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Search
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.obsidianfit.app.data.media.ExerciseThumbSource
import com.obsidianfit.app.data.media.ExerciseVideoSource
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.ui.components.AnatomicalVisualStage
import com.obsidianfit.app.ui.components.ExerciseThumbnailTile
import com.obsidianfit.app.ui.components.ObsidianPill
import com.obsidianfit.app.ui.components.PreferenceActionStrip
import com.obsidianfit.app.ui.theme.ObsidianColors
import com.obsidianfit.app.ui.theme.ObsidianTextStyles

enum class LibraryPrefFilter(val label: String) {
    ALL("All"),
    REQUIRED("Required"),
    FAVORITE("Favorites"),
    DISLIKED("Disliked"),
    BANNED("Banned"),
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LibraryScreen(
    exercises: List<Exercise>,
    muscleGroups: List<MuscleGroupInfo>,
    resolveVideo: (String) -> ExerciseVideoSource?,
    resolveThumb: (String) -> ExerciseThumbSource?,
    onSetPreference: (String, ExercisePreference) -> Unit,
    onWatchVideo: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    var query by remember { mutableStateOf("") }
    var selectedGroupId by remember { mutableStateOf<String?>(null) }
    var prefFilter by remember { mutableStateOf(LibraryPrefFilter.ALL) }
    var detailExerciseId by remember { mutableStateOf<String?>(null) }

    val groupNameMap = remember(muscleGroups) { muscleGroups.associate { it.id to it.name } }

    val filtered = remember(exercises, query, selectedGroupId, prefFilter) {
        val q = query.trim().lowercase()
        exercises.filter { ex ->
            val matchesGroup = selectedGroupId == null || ex.muscleGroupId == selectedGroupId
            val matchesPref = when (prefFilter) {
                LibraryPrefFilter.ALL -> true
                LibraryPrefFilter.REQUIRED -> ex.preference == ExercisePreference.REQUIRED
                LibraryPrefFilter.FAVORITE -> ex.preference == ExercisePreference.FAVORITE
                LibraryPrefFilter.DISLIKED -> ex.preference == ExercisePreference.DISLIKED
                LibraryPrefFilter.BANNED -> ex.preference == ExercisePreference.BANNED
            }
            val matchesQuery = q.isEmpty() ||
                ex.name.lowercase().contains(q) ||
                ex.equipment.lowercase().contains(q) ||
                ex.muscleGroupId.lowercase().contains(q) ||
                ex.targetMuscle?.lowercase()?.contains(q) == true ||
                ex.mechanic?.lowercase()?.contains(q) == true ||
                ex.searchAliases.any { alias -> alias.lowercase().contains(q) }
            matchesGroup && matchesPref && matchesQuery
        }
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
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(text = "EXERCISE CATALOG", style = ObsidianTextStyles.eyebrow)
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.Bottom,
                    ) {
                        Text(text = "Library & Weights", style = MaterialTheme.typography.headlineLarge)
                        Text(
                            text = "${filtered.size} / ${exercises.size}",
                            style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.Cyan),
                        )
                    }
                }
            }

            // Search Bar
            item {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(48.dp)
                        .clip(RoundedCornerShape(14.dp))
                        .background(ObsidianColors.Surface1)
                        .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(14.dp))
                        .padding(horizontal = 14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Search,
                        contentDescription = null,
                        tint = ObsidianColors.TextSecondary,
                        modifier = Modifier.size(19.dp),
                    )
                    Spacer(modifier = Modifier.width(10.dp))
                    Box(modifier = Modifier.weight(1f)) {
                        if (query.isEmpty()) {
                            Text(
                                text = "Search ${exercises.size} exercises, cables, machines...",
                                style = MaterialTheme.typography.bodyMedium.copy(color = ObsidianColors.TextTertiary),
                            )
                        }
                        BasicTextField(
                            value = query,
                            onValueChange = { query = it },
                            singleLine = true,
                            textStyle = MaterialTheme.typography.bodyLarge,
                            cursorBrush = SolidColor(ObsidianColors.Cyan),
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                    if (query.isNotEmpty()) {
                        Icon(
                            imageVector = Icons.Rounded.Close,
                            contentDescription = "Clear",
                            tint = ObsidianColors.TextSecondary,
                            modifier = Modifier
                                .size(18.dp)
                                .clickable { query = "" },
                        )
                    }
                }
            }

            // Muscle Group Filter Chips
            item {
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    item {
                        FilterChipPill(
                            label = "All Muscles",
                            selected = selectedGroupId == null,
                            accent = ObsidianColors.Cyan,
                            onClick = { selectedGroupId = null },
                        )
                    }
                    items(muscleGroups, key = { it.id }) { group ->
                        FilterChipPill(
                            label = group.name,
                            selected = selectedGroupId == group.id,
                            accent = ObsidianColors.Cyan,
                            onClick = { selectedGroupId = if (selectedGroupId == group.id) null else group.id },
                        )
                    }
                }
            }

            // Preference Filter Chips
            item {
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(LibraryPrefFilter.entries) { filter ->
                        val accent = when (filter) {
                            LibraryPrefFilter.REQUIRED -> ObsidianColors.Cyan
                            LibraryPrefFilter.FAVORITE -> ObsidianColors.Amber
                            LibraryPrefFilter.DISLIKED -> Color(0xFFFB923C)
                            LibraryPrefFilter.BANNED -> ObsidianColors.Rose
                            LibraryPrefFilter.ALL -> ObsidianColors.TextPrimary
                        }
                        FilterChipPill(
                            label = filter.label,
                            selected = prefFilter == filter,
                            accent = accent,
                            onClick = { prefFilter = filter },
                        )
                    }
                }
            }

            // Exercise Cards
            items(filtered, key = { it.id }) { exercise ->
                val hasVideo = resolveVideo(exercise.id) != null
                ExerciseLibraryCard(
                    exercise = exercise,
                    muscleGroupName = groupNameMap[exercise.muscleGroupId] ?: exercise.muscleGroupId,
                    thumbSource = resolveThumb(exercise.id),
                    hasRealVideo = hasVideo,
                    onClick = { detailExerciseId = exercise.id },
                )
            }
        }
    }

    val selectedExercise = detailExerciseId?.let { id -> exercises.firstOrNull { it.id == id } }
    if (selectedExercise != null) {
        val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet(
            onDismissRequest = { detailExerciseId = null },
            sheetState = sheetState,
            containerColor = ObsidianColors.Surface1,
            contentColor = ObsidianColors.TextPrimary,
        ) {
            ExerciseDetailSheetContent(
                exercise = selectedExercise,
                muscleGroupName = groupNameMap[selectedExercise.muscleGroupId] ?: selectedExercise.muscleGroupId,
                videoSource = resolveVideo(selectedExercise.id),
                thumbSource = resolveThumb(selectedExercise.id),
                onSetPreference = { pref -> onSetPreference(selectedExercise.id, pref) },
                onWatchVideo = { onWatchVideo(selectedExercise.videoUrl) },
            )
        }
    }
}

@Composable
private fun FilterChipPill(
    label: String,
    selected: Boolean,
    accent: Color,
    onClick: () -> Unit,
) {
    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .background(if (selected) accent.copy(alpha = 0.16f) else ObsidianColors.Surface1)
            .border(
                1.dp,
                if (selected) accent.copy(alpha = 0.65f) else ObsidianColors.HairlineBorder,
                RoundedCornerShape(999.dp),
            )
            .clickable(onClick = onClick)
            .padding(horizontal = 13.dp, vertical = 7.dp),
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium.copy(
                color = if (selected) accent else ObsidianColors.TextSecondary,
                fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
            ),
        )
    }
}

@Composable
private fun ExerciseLibraryCard(
    exercise: Exercise,
    muscleGroupName: String,
    thumbSource: ExerciseThumbSource?,
    hasRealVideo: Boolean,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(ObsidianColors.Surface1)
            .border(1.dp, ObsidianColors.HairlineBorder, RoundedCornerShape(16.dp))
            .clickable(onClick = onClick)
            .padding(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        ExerciseThumbnailTile(
            muscleGroupId = exercise.muscleGroupId,
            thumbSource = thumbSource,
            hasRealVideo = hasRealVideo,
        )
        Spacer(modifier = Modifier.width(12.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = exercise.name,
                style = MaterialTheme.typography.titleMedium,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(modifier = Modifier.height(3.dp))
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                Text(
                    text = "$muscleGroupName · ${exercise.equipment.replace('-', ' ').replaceFirstChar { it.uppercase() }}",
                    style = MaterialTheme.typography.bodyMedium.copy(fontSize = 12.sp),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
        Spacer(modifier = Modifier.width(8.dp))
        if (exercise.preference != ExercisePreference.NEUTRAL) {
            val color = when (exercise.preference) {
                ExercisePreference.REQUIRED -> ObsidianColors.Cyan
                ExercisePreference.FAVORITE -> ObsidianColors.Amber
                ExercisePreference.DISLIKED -> Color(0xFFFB923C)
                ExercisePreference.BANNED -> ObsidianColors.Rose
                ExercisePreference.NEUTRAL -> ObsidianColors.TextSecondary
            }
            ObsidianPill(
                text = exercise.preference.label,
                accentColor = color,
                filled = true,
            )
            Spacer(modifier = Modifier.width(4.dp))
        }
        Icon(
            imageVector = Icons.Rounded.ChevronRight,
            contentDescription = null,
            tint = ObsidianColors.TextTertiary,
            modifier = Modifier.size(18.dp),
        )
    }
}

@Composable
private fun ExerciseDetailSheetContent(
    exercise: Exercise,
    muscleGroupName: String,
    videoSource: ExerciseVideoSource?,
    thumbSource: ExerciseThumbSource?,
    onSetPreference: (ExercisePreference) -> Unit,
    onWatchVideo: () -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp)
            .padding(bottom = 32.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        AnatomicalVisualStage(
            exercise = exercise,
            videoSource = videoSource,
            thumbSource = thumbSource,
            onWatchVideo = onWatchVideo,
            stageHeight = 220.dp,
        )

        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(text = exercise.name, style = MaterialTheme.typography.headlineMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                ObsidianPill(text = muscleGroupName, accentColor = ObsidianColors.Cyan, filled = true)
                exercise.targetMuscle?.takeIf { it.isNotBlank() }?.let { target ->
                    ObsidianPill(
                        text = target.replace('-', ' ').replaceFirstChar { it.uppercase() },
                        accentColor = ObsidianColors.Cobalt,
                        filled = true,
                    )
                }
                ObsidianPill(text = "${exercise.defaultSets} × ${exercise.repRange}", accentColor = ObsidianColors.TextSecondary)
                ObsidianPill(text = "${exercise.restSeconds}s rest", accentColor = ObsidianColors.TextSecondary)
            }
        }

        PreferenceActionStrip(
            current = exercise.preference,
            onSelect = onSetPreference,
        )

        Text(
            text = exercise.shortBlurb,
            style = MaterialTheme.typography.bodyLarge.copy(color = ObsidianColors.TextPrimary.copy(alpha = 0.9f)),
        )

        if (exercise.formSteps.isNotEmpty()) {
            Text(text = "FORM CUES", style = ObsidianTextStyles.eyebrow)
            exercise.formSteps.forEachIndexed { idx, step ->
                Row(verticalAlignment = Alignment.Top) {
                    Box(
                        modifier = Modifier
                            .size(22.dp)
                            .clip(CircleShape)
                            .background(ObsidianColors.Cyan.copy(alpha = 0.16f)),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            text = "${idx + 1}",
                            style = ObsidianTextStyles.monoLabel.copy(color = ObsidianColors.Cyan),
                        )
                    }
                    Spacer(modifier = Modifier.width(10.dp))
                    Text(
                        text = step,
                        style = MaterialTheme.typography.bodyMedium.copy(color = ObsidianColors.TextPrimary),
                        modifier = Modifier.weight(1f),
                    )
                }
            }
        }
    }
}

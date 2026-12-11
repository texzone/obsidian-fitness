package com.obsidianfit.app

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.browser.customtabs.CustomTabsIntent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.obsidianfit.app.ui.ObsidianFitViewModel
import com.obsidianfit.app.ui.components.ObsidianBottomNavBar
import com.obsidianfit.app.ui.components.ObsidianTab
import com.obsidianfit.app.ui.screens.ActiveWorkoutScreen
import com.obsidianfit.app.ui.screens.LibraryScreen
import com.obsidianfit.app.ui.screens.TodayScreen
import com.obsidianfit.app.ui.screens.UpdatesHistoryScreen
import com.obsidianfit.app.ui.theme.ObsidianColors
import com.obsidianfit.app.ui.theme.ObsidianFitTheme
import kotlinx.coroutines.delay

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
        )
        setContent {
            ObsidianFitTheme {
                ObsidianFitAppRoot()
            }
        }
    }
}

@Composable
fun ObsidianFitAppRoot(viewModel: ObsidianFitViewModel = viewModel()) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val context = LocalContext.current

    val zipPickerLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.OpenDocument()
    ) { uri: Uri? ->
        if (uri != null) {
            context.contentResolver.openInputStream(uri)?.let { stream ->
                viewModel.importZipStream(stream)
            }
        }
    }

    val openYoutubeUrl: (String) -> Unit = { url ->
        if (url.isNotBlank()) {
            val uri = Uri.parse(url)
            val ytIntent = Intent(Intent.ACTION_VIEW, uri).apply {
                setPackage("com.google.android.youtube")
            }
            val started = runCatching {
                context.startActivity(ytIntent)
                true
            }.getOrDefault(false)
            if (!started) {
                runCatching {
                    CustomTabsIntent.Builder().build().launchUrl(context, uri)
                }.onFailure {
                    runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, uri)) }
                }
            }
        }
    }

    LaunchedEffect(state.toastMessage) {
        if (state.toastMessage != null) {
            delay(3_200L)
            viewModel.clearToast()
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(ObsidianColors.Canvas)
    ) {
        when (state.selectedTab) {
            ObsidianTab.TODAY -> TodayScreen(
                plannedWorkout = state.plannedWorkout,
                splits = state.splits,
                muscleGroups = state.muscleGroups,
                recoveryStatuses = state.recoveryStatuses,
                settings = state.settings,
                totalExercises = state.exercises.size,
                completedSessionsCount = state.history.size,
                hasActiveSession = state.activeSession != null,
                onSelectSplit = viewModel::selectSplit,
                onApplyCustomPair = viewModel::applyCustomPair,
                onStartWorkout = viewModel::startPlannedWorkout,
                onResumeWorkout = { viewModel.selectTab(ObsidianTab.WORKOUT) },
                onOpenUpdates = { viewModel.selectTab(ObsidianTab.UPDATES) },
            )

            ObsidianTab.WORKOUT -> {
                val activeExId = state.activeSession?.currentExercise?.id
                ActiveWorkoutScreen(
                    session = state.activeSession,
                    weightUnit = state.settings.weightUnit,
                    previousPerformance = state.currentPreviousPerformance,
                    videoSource = activeExId?.let(viewModel::resolveVideo),
                    thumbSource = activeExId?.let(viewModel::resolveThumb),
                    restRemainingSeconds = state.restRemainingSeconds,
                    restTotalSeconds = state.restTotalSeconds,
                    onStartPlannedWorkout = viewModel::startPlannedWorkout,
                    onWatchVideo = openYoutubeUrl,
                    onUpdateSetWeight = viewModel::updateSetWeight,
                    onUpdateSetReps = viewModel::updateSetReps,
                    onToggleSetComplete = viewModel::toggleSetComplete,
                    onAddSet = viewModel::addSet,
                    onRemoveSet = viewModel::removeSet,
                    onSetPreference = viewModel::setExercisePreference,
                    onSwapExercise = { viewModel.swapCurrentExercise() },
                    onNextExercise = viewModel::nextExercise,
                    onStartBlock2 = viewModel::startBlock2,
                    onFinishAndSave = viewModel::finishAndSaveSession,
                    onDiscardSession = viewModel::discardSession,
                    onRestAdd15s = viewModel::add15sToRestTimer,
                    onRestSkip = viewModel::skipRestTimer,
                )
            }

            ObsidianTab.LIBRARY -> LibraryScreen(
                exercises = state.exercises,
                muscleGroups = state.muscleGroups,
                resolveVideo = viewModel::resolveVideo,
                resolveThumb = viewModel::resolveThumb,
                onSetPreference = viewModel::setExercisePreference,
                onWatchVideo = openYoutubeUrl,
            )

            ObsidianTab.UPDATES -> UpdatesHistoryScreen(
                settings = state.settings,
                totalExercises = state.exercises.size,
                syncedVideosCount = state.syncedVideosCount,
                history = state.history,
                isSyncing = state.isSyncing,
                syncStatusBanner = state.syncBanner,
                onSaveSyncConfig = viewModel::saveSyncConfig,
                onCheckForUpdates = { url, token -> viewModel.checkForUpdates(url, token) },
                onImportZipClicked = {
                    zipPickerLauncher.launch(arrayOf("application/zip", "application/octet-stream"))
                },
                onInstallAppUpdate = {
                    viewModel.downloadAndPrepareApkInstall { intent ->
                        runCatching { context.startActivity(intent) }
                    }
                },
                onSelectWeightUnit = viewModel::setWeightUnit,
                onSelectRestOverride = viewModel::setRestOverride,
                onSelectCadence = viewModel::setWeeklyCadence,
            )
        }

        // Sleek floating obsidian bottom navigation bar
        ObsidianBottomNavBar(
            selectedTab = state.selectedTab,
            hasActiveSession = state.activeSession != null,
            onSelectTab = viewModel::selectTab,
            modifier = Modifier.align(Alignment.BottomCenter),
        )

        // Subtle obsidian toast pill at top
        AnimatedVisibility(
            visible = state.toastMessage != null,
            enter = fadeIn(),
            exit = fadeOut(),
            modifier = Modifier
                .align(Alignment.TopCenter)
                .statusBarsPadding()
                .padding(top = 12.dp, start = 20.dp, end = 20.dp),
        ) {
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(999.dp))
                    .background(Color(0xEE101C28))
                    .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.6f), RoundedCornerShape(999.dp))
                    .padding(horizontal = 16.dp, vertical = 9.dp),
            ) {
                Text(
                    text = state.toastMessage.orEmpty(),
                    style = MaterialTheme.typography.labelLarge.copy(color = ObsidianColors.TextPrimary),
                )
            }
        }
    }
}

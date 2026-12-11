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
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Timer
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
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
import com.obsidianfit.app.ui.theme.ObsidianTextStyles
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
    val lifecycleOwner = LocalLifecycleOwner.current
    val haptics = LocalHapticFeedback.current

    // Keep wall-clock rest timer accurate immediately on screen unlock / resume
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                viewModel.refreshRestTimer()
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    // Haptic completion cue whenever wall-clock rest hits 0:00
    LaunchedEffect(state.restFinishedEventNonce) {
        if (state.restFinishedEventNonce > 0) {
            haptics.performHapticFeedback(HapticFeedbackType.LongPress)
        }
    }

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
                onSelectSingleMuscle = viewModel::applySingleMuscleFocus,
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
                    muscleGroups = state.muscleGroups,
                    onContinueMuscleGroup = viewModel::continueMuscleGroup,
                    currentProgression = state.currentProgression,
                    sessionPrCount = state.sessionPrCount,
                    onApplyWeightToRemaining = viewModel::applyWeightToRemainingSets,
                    onSelectEffortFeel = viewModel::setCurrentEffortFeel,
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
                selectedSessionDetail = state.selectedSessionDetail,
                onSelectSession = viewModel::openSessionDetail,
                onDismissSessionDetail = viewModel::closeSessionDetail,
            )
        }

        // Compact floating live rest timer pill in top chrome when tabbed away from Workout
        AnimatedVisibility(
            visible = state.restRemainingSeconds > 0 && state.selectedTab != ObsidianTab.WORKOUT,
            enter = fadeIn(),
            exit = fadeOut(),
            modifier = Modifier
                .align(Alignment.TopCenter)
                .statusBarsPadding()
                .padding(top = 8.dp),
        ) {
            val mins = state.restRemainingSeconds / 60
            val secs = state.restRemainingSeconds % 60
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(999.dp))
                    .background(Color(0xF00E1D27))
                    .border(1.dp, ObsidianColors.Cyan.copy(alpha = 0.75f), RoundedCornerShape(999.dp))
                    .clickable { viewModel.selectTab(ObsidianTab.WORKOUT) }
                    .padding(horizontal = 14.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    imageVector = Icons.Rounded.Timer,
                    contentDescription = null,
                    tint = ObsidianColors.Cyan,
                    modifier = Modifier.size(15.dp),
                )
                Spacer(modifier = Modifier.width(6.dp))
                Text(
                    text = "REST %d:%02d · Tap to return".format(mins, secs),
                    style = ObsidianTextStyles.monoLabel.copy(
                        color = ObsidianColors.Cyan,
                        fontSize = 11.sp,
                    ),
                )
            }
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

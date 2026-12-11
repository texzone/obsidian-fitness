package com.obsidianfit.app.ui

import android.app.Application
import android.content.Intent
import android.net.Uri
import androidx.core.content.FileProvider
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.obsidianfit.app.data.local.CatalogMappers.toDomain
import com.obsidianfit.app.data.local.ExercisePreferenceEntity
import com.obsidianfit.app.data.local.ObsidianFitDatabase
import com.obsidianfit.app.data.local.SettingsDataStore
import com.obsidianfit.app.data.local.WorkoutSessionEntity
import com.obsidianfit.app.data.local.WorkoutSetLogEntity
import com.obsidianfit.app.data.media.ExerciseThumbSource
import com.obsidianfit.app.data.media.ExerciseVideoSource
import com.obsidianfit.app.data.media.MediaResolver
import com.obsidianfit.app.data.model.AppSettings
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.MuscleRecoveryStatus
import com.obsidianfit.app.data.model.PreviousExercisePerformance
import com.obsidianfit.app.data.model.PreviousSetRecord
import com.obsidianfit.app.data.model.WeeklyCadence
import com.obsidianfit.app.data.model.WeightUnit
import com.obsidianfit.app.data.model.WorkoutHistorySummary
import com.obsidianfit.app.data.model.WorkoutSplit
import com.obsidianfit.app.data.sync.CatalogSyncEngine
import com.obsidianfit.app.data.sync.SyncOutcome
import com.obsidianfit.app.domain.ActiveSessionState
import com.obsidianfit.app.domain.CompletedExerciseRecord
import com.obsidianfit.app.domain.LoggedSetDraft
import com.obsidianfit.app.domain.SessionPhase
import com.obsidianfit.app.domain.SplitRecommendationEngine
import com.obsidianfit.app.domain.WorkoutSelectionEngine
import com.obsidianfit.app.ui.components.ObsidianTab
import com.obsidianfit.app.ui.screens.PlannedWorkoutConfig
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.io.InputStream
import java.util.UUID

data class ObsidianFitUiState(
    val selectedTab: ObsidianTab = ObsidianTab.TODAY,
    val muscleGroups: List<MuscleGroupInfo> = emptyList(),
    val splits: List<WorkoutSplit> = emptyList(),
    val exercises: List<Exercise> = emptyList(),
    val recoveryStatuses: List<MuscleRecoveryStatus> = emptyList(),
    val plannedWorkout: PlannedWorkoutConfig? = null,
    val activeSession: ActiveSessionState? = null,
    val currentPreviousPerformance: PreviousExercisePerformance? = null,
    val history: List<WorkoutHistorySummary> = emptyList(),
    val settings: AppSettings = AppSettings(),
    val syncedVideosCount: Int = 0,
    val isSyncing: Boolean = false,
    val syncBanner: String? = null,
    val toastMessage: String? = null,
    val restRemainingSeconds: Int = 0,
    val restTotalSeconds: Int = 0,
)

class ObsidianFitViewModel(application: Application) : AndroidViewModel(application) {
    private val db = ObsidianFitDatabase.getInstance(application)
    private val catalogDao = db.catalogDao()
    private val preferenceDao = db.preferenceDao()
    private val workoutLogDao = db.workoutLogDao()
    private val settingsStore = SettingsDataStore(application)
    val mediaResolver = MediaResolver(application)
    private val syncEngine = CatalogSyncEngine(application, catalogDao, settingsStore, mediaResolver)
    private val selectionEngine = WorkoutSelectionEngine()
    private val splitEngine = SplitRecommendationEngine()

    private val selectedTabFlow = MutableStateFlow(ObsidianTab.TODAY)
    private val manualPlanFlow = MutableStateFlow<PlannedWorkoutConfig?>(null)
    private val activeSessionFlow = MutableStateFlow<ActiveSessionState?>(null)
    private val previousPerfFlow = MutableStateFlow<PreviousExercisePerformance?>(null)
    private val isSyncingFlow = MutableStateFlow(false)
    private val syncBannerFlow = MutableStateFlow<String?>(null)
    private val toastMessageFlow = MutableStateFlow<String?>(null)
    private val restTimerFlow = MutableStateFlow(0 to 0)
    private val mediaRefreshNonce = MutableStateFlow(0)

    private var restTimerJob: Job? = null

    private val catalogCombinedFlow = combine(
        catalogDao.observeMuscleGroups(),
        catalogDao.observeSplits(),
        catalogDao.observeActiveExercises(),
        preferenceDao.observePreferences(),
        mediaRefreshNonce,
    ) { groupEntities, splitEntities, exerciseEntities, prefEntities, _ ->
        val prefMap = prefEntities.associate { it.exerciseId to ExercisePreference.fromString(it.preference) }
        val groups = groupEntities.map { it.toDomain() }
        val splits = splitEntities.map { it.toDomain() }
        val exercises = exerciseEntities.map { it.toDomain(prefMap[it.id] ?: ExercisePreference.NEUTRAL) }
        Triple(groups, splits, exercises)
    }

    private val historyAndSettingsFlow = combine(
        workoutLogDao.observeCompletedSessions(),
        workoutLogDao.observeAllSetLogs(),
        settingsStore.settingsFlow,
    ) { sessions, setLogs, settings ->
        Triple(sessions, setLogs, settings)
    }

    private val interactionFlow = combine(
        selectedTabFlow,
        manualPlanFlow,
        activeSessionFlow,
        previousPerfFlow,
        restTimerFlow,
    ) { tab, manualPlan, session, prevPerf, rest ->
        InteractionSnapshot(tab, manualPlan, session, prevPerf, rest.first, rest.second)
    }

    private val statusFlow = combine(
        isSyncingFlow,
        syncBannerFlow,
        toastMessageFlow,
    ) { syncing, banner, toast ->
        Triple(syncing, banner, toast)
    }

    val uiState: StateFlow<ObsidianFitUiState> = combine(
        catalogCombinedFlow,
        historyAndSettingsFlow,
        interactionFlow,
        statusFlow,
    ) { (groups, splits, exercises), (sessions, setLogs, settings), interaction, (syncing, banner, toast) ->
        val now = System.currentTimeMillis()
        val recovery = splitEngine.computeRecoveryStatuses(groups, sessions, now)
        val groupNames = groups.associate { it.id to it.name }

        val recommendedSplit = splitEngine.recommendSplit(splits, recovery, sessions, settings.weeklyCadence)
        val defaultPlan = recommendedSplit?.let { split ->
            PlannedWorkoutConfig(
                splitId = split.id,
                title = split.name,
                subtitle = split.shortLabel,
                block1GroupId = split.block1GroupId,
                block1GroupName = groupNames[split.block1GroupId] ?: split.block1GroupId,
                block1Count = split.block1Count,
                block2GroupId = split.block2GroupId,
                block2GroupName = groupNames[split.block2GroupId] ?: split.block2GroupId,
                block2Count = split.block2Count,
                estimatedMinutes = split.estimatedMinutes,
                rationale = split.rationale,
                isRecommended = true,
            )
        }

        val logsBySession = setLogs.groupBy { it.sessionId }
        val history = sessions.map { s ->
            val logs = logsBySession[s.sessionId].orEmpty()
            WorkoutHistorySummary(
                sessionId = s.sessionId,
                startedAtMillis = s.startedAtMillis,
                completedAtMillis = s.completedAtMillis ?: s.startedAtMillis,
                splitName = s.splitName,
                group1Id = s.group1Id,
                group2Id = s.group2Id,
                totalExercises = logs.map { it.exerciseId }.distinct().size,
                totalSets = logs.size,
                totalVolume = logs.sumOf { it.weight * it.reps },
            )
        }

        // Keep current active exercise preference freshly synchronized with Room
        val freshExercisesById = exercises.associateBy { it.id }
        val syncedSession = interaction.session?.let { active ->
            val updatedCurrent = active.currentExercise?.let { freshExercisesById[it.id] ?: it }
            active.copy(currentExercise = updatedCurrent)
        }

        ObsidianFitUiState(
            selectedTab = interaction.tab,
            muscleGroups = groups,
            splits = splits,
            exercises = exercises,
            recoveryStatuses = recovery,
            plannedWorkout = interaction.manualPlan ?: defaultPlan,
            activeSession = syncedSession,
            currentPreviousPerformance = interaction.prevPerf,
            history = history,
            settings = settings,
            syncedVideosCount = mediaResolver.countAvailableVideos(exercises.map { it.id }),
            isSyncing = syncing,
            syncBanner = banner,
            toastMessage = toast,
            restRemainingSeconds = interaction.restRemaining,
            restTotalSeconds = interaction.restTotal,
        )
    }.stateIn(
        scope = viewModelScope,
        started = SharingStarted.WhileSubscribed(5_000),
        initialValue = ObsidianFitUiState(),
    )

    init {
        viewModelScope.launch {
            syncEngine.ensureSeedLoaded()
            mediaRefreshNonce.update { it + 1 }
            // Silently check for updates on launch if a GitHub sync URL is configured
            val settings = settingsStore.getCurrentSettings()
            if (settings.syncManifestUrl.isNotBlank()) {
                checkForUpdates(settings.syncManifestUrl, settings.syncAccessToken, silentIfUpToDate = true)
            }
        }
    }

    fun selectTab(tab: ObsidianTab) {
        selectedTabFlow.value = tab
    }

    fun clearToast() {
        toastMessageFlow.value = null
    }

    fun resolveVideo(exerciseId: String): ExerciseVideoSource? = mediaResolver.resolveVideo(exerciseId)
    fun resolveThumb(exerciseId: String): ExerciseThumbSource? = mediaResolver.resolveThumbnail(exerciseId)

    fun selectSplit(split: WorkoutSplit) {
        val groupNames = uiState.value.muscleGroups.associate { it.id to it.name }
        manualPlanFlow.value = PlannedWorkoutConfig(
            splitId = split.id,
            title = split.name,
            subtitle = split.shortLabel,
            block1GroupId = split.block1GroupId,
            block1GroupName = groupNames[split.block1GroupId] ?: split.block1GroupId,
            block1Count = split.block1Count,
            block2GroupId = split.block2GroupId,
            block2GroupName = groupNames[split.block2GroupId] ?: split.block2GroupId,
            block2Count = split.block2Count,
            estimatedMinutes = split.estimatedMinutes,
            rationale = split.rationale,
            isRecommended = false,
        )
    }

    fun applyCustomPair(group1Id: String, count1: Int, group2Id: String, count2: Int) {
        val groupNames = uiState.value.muscleGroups.associate { it.id to it.name }
        val g1Name = groupNames[group1Id] ?: group1Id
        val g2Name = groupNames[group2Id] ?: group2Id
        manualPlanFlow.value = PlannedWorkoutConfig(
            splitId = null,
            title = "$g1Name + $g2Name",
            subtitle = "Custom Pair",
            block1GroupId = group1Id,
            block1GroupName = g1Name,
            block1Count = count1,
            block2GroupId = group2Id,
            block2GroupName = g2Name,
            block2Count = count2,
            estimatedMinutes = (count1 + count2) * 8 + 5,
            rationale = "Custom sequential pair: finish all $count1 $g1Name exercises first, then shift cleanly into $count2 $g2Name exercises.",
            isRecommended = false,
        )
    }

    fun startPlannedWorkout() {
        val state = uiState.value
        val plan = state.plannedWorkout ?: return
        viewModelScope.launch {
            val allExercises = state.exercises
            val (effectiveB1, note1) = selectionEngine.effectiveBlockTarget(allExercises, plan.block1GroupId, plan.block1Count)
            val (effectiveB2, _) = selectionEngine.effectiveBlockTarget(allExercises, plan.block2GroupId, plan.block2Count)
            val lastIds = workoutLogDao.getLastSessionExerciseIdsForMuscleGroup(plan.block1GroupId).toSet()

            val firstExercise = selectionEngine.drawNextExercise(
                allExercises = allExercises,
                activeMuscleGroupId = plan.block1GroupId,
                completedIds = emptySet(),
                skippedIds = emptySet(),
                lastSessionExerciseIds = lastIds,
                isFirstInGroup = true,
            )

            if (firstExercise == null) {
                toastMessageFlow.value = "All ${plan.block1GroupName} exercises are banned — unban one in Library."
                return@launch
            }

            val (drafts, prevPerf) = buildInitialSets(firstExercise)
            previousPerfFlow.value = prevPerf
            activeSessionFlow.value = ActiveSessionState(
                sessionId = UUID.randomUUID().toString(),
                splitName = "${plan.block1GroupName} & ${plan.block2GroupName}",
                startedAtMillis = System.currentTimeMillis(),
                block1GroupId = plan.block1GroupId,
                block1GroupName = plan.block1GroupName,
                block1TargetCount = effectiveB1.coerceAtLeast(1),
                block2GroupId = plan.block2GroupId,
                block2GroupName = plan.block2GroupName,
                block2TargetCount = effectiveB2.coerceAtLeast(1),
                phase = SessionPhase.BLOCK_1,
                currentExercise = firstExercise,
                currentSets = drafts,
                requiredExpansionNote = note1,
            )
            selectedTabFlow.value = ObsidianTab.WORKOUT
        }
    }

    fun updateSetWeight(index: Int, value: String) {
        activeSessionFlow.update { session ->
            session ?: return@update null
            val updated = session.currentSets.mapIndexed { i, draft ->
                if (i == index) draft.copy(weightText = value) else draft
            }
            session.copy(currentSets = updated)
        }
    }

    fun updateSetReps(index: Int, value: String) {
        activeSessionFlow.update { session ->
            session ?: return@update null
            val updated = session.currentSets.mapIndexed { i, draft ->
                if (i == index) draft.copy(repsText = value) else draft
            }
            session.copy(currentSets = updated)
        }
    }

    fun toggleSetComplete(index: Int) {
        val current = activeSessionFlow.value ?: return
        val target = current.currentSets.getOrNull(index) ?: return
        val nowCompleted = !target.completed
        activeSessionFlow.update { session ->
            session ?: return@update null
            val updated = session.currentSets.mapIndexed { i, draft ->
                if (i == index) draft.copy(completed = nowCompleted) else draft
            }
            session.copy(currentSets = updated)
        }
        if (nowCompleted) {
            val overrideSec = uiState.value.settings.restTimerOverrideSeconds
            val restSec = if (overrideSec > 0) overrideSec else (current.currentExercise?.restSeconds ?: 60)
            startRestTimer(restSec)
        }
    }

    fun addSet() {
        activeSessionFlow.update { session ->
            session ?: return@update null
            val last = session.currentSets.lastOrNull()
            val next = LoggedSetDraft(
                setNumber = session.currentSets.size + 1,
                weightText = last?.weightText.orEmpty(),
                repsText = last?.repsText ?: defaultRepsFromRange(session.currentExercise?.repRange),
                completed = false,
            )
            session.copy(currentSets = session.currentSets + next)
        }
    }

    fun removeSet() {
        activeSessionFlow.update { session ->
            session ?: return@update null
            if (session.currentSets.size <= 1) return@update session
            session.copy(currentSets = session.currentSets.dropLast(1))
        }
    }

    fun setExercisePreference(exerciseId: String, preference: ExercisePreference) {
        viewModelScope.launch {
            if (preference == ExercisePreference.NEUTRAL) {
                preferenceDao.deletePreference(exerciseId)
            } else {
                preferenceDao.upsertPreference(
                    ExercisePreferenceEntity(
                        exerciseId = exerciseId,
                        preference = preference.name,
                        updatedAtMillis = System.currentTimeMillis(),
                    )
                )
            }
            // If Ali bans the exercise currently on screen during a live workout, immediately swap it out!
            val active = activeSessionFlow.value
            if (preference == ExercisePreference.BANNED && active?.currentExercise?.id == exerciseId) {
                swapCurrentExercise(bannedId = exerciseId)
                toastMessageFlow.value = "Banned exercise — swapped to a fresh ${active.activeGroupName} movement"
            }
        }
    }

    fun swapCurrentExercise(bannedId: String? = null) {
        val active = activeSessionFlow.value ?: return
        val currentEx = active.currentExercise ?: return
        viewModelScope.launch {
            val allExercises = uiState.value.exercises.map { ex ->
                if (ex.id == bannedId) ex.copy(preference = ExercisePreference.BANNED) else ex
            }
            val updatedSkipped = active.skippedInBlockIds + currentEx.id
            val lastIds = workoutLogDao.getLastSessionExerciseIdsForMuscleGroup(active.activeGroupId).toSet()
            val replacement = selectionEngine.drawNextExercise(
                allExercises = allExercises,
                activeMuscleGroupId = active.activeGroupId,
                completedIds = active.completedExerciseIds,
                skippedIds = updatedSkipped,
                lastSessionExerciseIds = lastIds,
                isFirstInGroup = active.activeCompletedCount == 0,
            )
            if (replacement == null) {
                toastMessageFlow.value = "No other ${active.activeGroupName} exercises available to swap"
                return@launch
            }
            val (drafts, prevPerf) = buildInitialSets(replacement)
            previousPerfFlow.value = prevPerf
            skipRestTimer()
            activeSessionFlow.value = active.copy(
                currentExercise = replacement,
                currentSets = drafts,
                skippedInBlockIds = updatedSkipped,
            )
        }
    }

    fun nextExercise() {
        val active = activeSessionFlow.value ?: return
        val currentEx = active.currentExercise ?: return
        viewModelScope.launch {
            skipRestTimer()
            val recordedSets = active.currentSets.filter { it.completed }.ifEmpty { active.currentSets }
            val completedRecord = CompletedExerciseRecord(
                exercise = currentEx,
                muscleGroupId = active.activeGroupId,
                sets = recordedSets,
            )
            val updatedCompleted = active.completedExercises + completedRecord
            val newB1Count = if (active.phase == SessionPhase.BLOCK_1) active.block1CompletedCount + 1 else active.block1CompletedCount
            val newB2Count = if (active.phase == SessionPhase.BLOCK_2) active.block2CompletedCount + 1 else active.block2CompletedCount

            // Enforce strict non-mixing sequential transition
            if (active.phase == SessionPhase.BLOCK_1 && newB1Count >= active.block1TargetCount) {
                activeSessionFlow.value = active.copy(
                    phase = SessionPhase.BLOCK_TRANSITION,
                    currentExercise = null,
                    currentSets = emptyList(),
                    completedExercises = updatedCompleted,
                    block1CompletedCount = newB1Count,
                )
                return@launch
            }
            if (active.phase == SessionPhase.BLOCK_2 && newB2Count >= active.block2TargetCount) {
                activeSessionFlow.value = active.copy(
                    phase = SessionPhase.COMPLETED,
                    currentExercise = null,
                    currentSets = emptyList(),
                    completedExercises = updatedCompleted,
                    block2CompletedCount = newB2Count,
                )
                return@launch
            }

            val lastIds = workoutLogDao.getLastSessionExerciseIdsForMuscleGroup(active.activeGroupId).toSet()
            val nextEx = selectionEngine.drawNextExercise(
                allExercises = uiState.value.exercises,
                activeMuscleGroupId = active.activeGroupId,
                completedIds = updatedCompleted.map { it.exercise.id }.toSet(),
                skippedIds = active.skippedInBlockIds,
                lastSessionExerciseIds = lastIds,
                isFirstInGroup = false,
            )

            if (nextEx == null) {
                val fallbackPhase = if (active.phase == SessionPhase.BLOCK_1) {
                    SessionPhase.BLOCK_TRANSITION
                } else {
                    SessionPhase.COMPLETED
                }
                activeSessionFlow.value = active.copy(
                    phase = fallbackPhase,
                    currentExercise = null,
                    currentSets = emptyList(),
                    completedExercises = updatedCompleted,
                    block1CompletedCount = newB1Count,
                    block2CompletedCount = newB2Count,
                )
                return@launch
            }

            val (drafts, prevPerf) = buildInitialSets(nextEx)
            previousPerfFlow.value = prevPerf
            activeSessionFlow.value = active.copy(
                currentExercise = nextEx,
                currentSets = drafts,
                completedExercises = updatedCompleted,
                block1CompletedCount = newB1Count,
                block2CompletedCount = newB2Count,
            )
        }
    }

    fun startBlock2() {
        val active = activeSessionFlow.value ?: return
        viewModelScope.launch {
            val lastIds = workoutLogDao.getLastSessionExerciseIdsForMuscleGroup(active.block2GroupId).toSet()
            val firstB2 = selectionEngine.drawNextExercise(
                allExercises = uiState.value.exercises,
                activeMuscleGroupId = active.block2GroupId,
                completedIds = active.completedExerciseIds,
                skippedIds = emptySet(),
                lastSessionExerciseIds = lastIds,
                isFirstInGroup = true,
            )
            if (firstB2 == null) {
                activeSessionFlow.value = active.copy(phase = SessionPhase.COMPLETED)
                return@launch
            }
            val (drafts, prevPerf) = buildInitialSets(firstB2)
            previousPerfFlow.value = prevPerf
            activeSessionFlow.value = active.copy(
                phase = SessionPhase.BLOCK_2,
                currentExercise = firstB2,
                currentSets = drafts,
                skippedInBlockIds = emptySet(),
            )
        }
    }

    fun finishAndSaveSession() {
        val active = activeSessionFlow.value ?: return
        viewModelScope.launch {
            val completedAt = System.currentTimeMillis()
            val sessionEntity = WorkoutSessionEntity(
                sessionId = active.sessionId,
                splitName = active.splitName,
                group1Id = active.block1GroupId,
                group2Id = active.block2GroupId,
                group1TargetCount = active.block1TargetCount,
                group2TargetCount = active.block2TargetCount,
                startedAtMillis = active.startedAtMillis,
                completedAtMillis = completedAt,
                status = "COMPLETED",
            )
            val logEntities = mutableListOf<WorkoutSetLogEntity>()
            active.completedExercises.forEachIndexed { exIdx, rec ->
                rec.sets.forEach { set ->
                    logEntities.add(
                        WorkoutSetLogEntity(
                            sessionId = active.sessionId,
                            exerciseId = rec.exercise.id,
                            muscleGroupId = rec.muscleGroupId,
                            exerciseOrder = exIdx,
                            setNumber = set.setNumber,
                            weight = set.weightText.toDoubleOrNull() ?: 0.0,
                            reps = set.repsText.toIntOrNull() ?: 0,
                            completedAtMillis = completedAt,
                        )
                    )
                }
            }
            workoutLogDao.saveCompletedSession(sessionEntity, logEntities)
            skipRestTimer()
            activeSessionFlow.value = null
            manualPlanFlow.value = null
            selectedTabFlow.value = ObsidianTab.TODAY
            toastMessageFlow.value = "Session saved — recovery timers updated"
        }
    }

    fun discardSession() {
        skipRestTimer()
        activeSessionFlow.value = null
        selectedTabFlow.value = ObsidianTab.TODAY
    }

    // --- Rest Timer ---

    private fun startRestTimer(seconds: Int) {
        restTimerJob?.cancel()
        restTimerFlow.value = seconds to seconds
        restTimerJob = viewModelScope.launch {
            var remaining = seconds
            while (remaining > 0) {
                delay(1_000L)
                remaining--
                restTimerFlow.value = remaining to restTimerFlow.value.second
            }
        }
    }

    fun add15sToRestTimer() {
        val (rem, total) = restTimerFlow.value
        val newRem = rem + 15
        val newTotal = maxOf(total, newRem)
        restTimerJob?.cancel()
        restTimerFlow.value = newRem to newTotal
        restTimerJob = viewModelScope.launch {
            var r = newRem
            while (r > 0) {
                delay(1_000L)
                r--
                restTimerFlow.value = r to newTotal
            }
        }
    }

    fun skipRestTimer() {
        restTimerJob?.cancel()
        restTimerFlow.value = 0 to 0
    }

    // --- Live Sync, ZIP Import & Settings ---

    fun saveSyncConfig(url: String, token: String) {
        viewModelScope.launch {
            settingsStore.updateSyncConfig(url, token)
        }
    }

    fun checkForUpdates(url: String, token: String, silentIfUpToDate: Boolean = false) {
        viewModelScope.launch {
            isSyncingFlow.value = true
            when (val outcome = syncEngine.syncFromRemote(url, token)) {
                is SyncOutcome.UpToDate -> {
                    syncBannerFlow.value = "Up to date (Catalog v${outcome.versionLabel})"
                    if (!silentIfUpToDate) {
                        toastMessageFlow.value = "Catalog v${outcome.versionLabel} is up to date"
                    }
                }
                is SyncOutcome.Updated -> {
                    mediaRefreshNonce.update { it + 1 }
                    val msg = "Synced v${outcome.versionLabel} · ${outcome.releaseNotes}"
                    syncBannerFlow.value = msg
                    toastMessageFlow.value = msg
                }
                is SyncOutcome.Error -> {
                    syncBannerFlow.value = outcome.message
                    if (!silentIfUpToDate) {
                        toastMessageFlow.value = outcome.message
                    }
                }
            }
            isSyncingFlow.value = false
        }
    }

    fun importZipStream(stream: InputStream) {
        viewModelScope.launch {
            isSyncingFlow.value = true
            when (val outcome = syncEngine.importZipStream(stream)) {
                is SyncOutcome.Updated -> {
                    mediaRefreshNonce.update { it + 1 }
                    val msg = "Imported ZIP v${outcome.versionLabel} · +${outcome.addedCount} new, ${outcome.downloadedMediaCount} videos"
                    syncBannerFlow.value = msg
                    toastMessageFlow.value = msg
                }
                is SyncOutcome.UpToDate -> {
                    syncBannerFlow.value = "ZIP bundle already matches v${outcome.versionLabel}"
                    toastMessageFlow.value = syncBannerFlow.value
                }
                is SyncOutcome.Error -> {
                    syncBannerFlow.value = outcome.message
                    toastMessageFlow.value = outcome.message
                }
            }
            isSyncingFlow.value = false
        }
    }

    fun downloadAndPrepareApkInstall(onInstallIntentReady: (Intent) -> Unit) {
        val settings = uiState.value.settings
        val update = settings.availableAppUpdate ?: return
        viewModelScope.launch {
            isSyncingFlow.value = true
            val resolvedManifestUrl = CatalogSyncEngine.resolveSyncInput(settings.syncManifestUrl, settings.syncAccessToken)
            val result = syncEngine.downloadAndVerifyApk(update, resolvedManifestUrl, settings.syncAccessToken)
            isSyncingFlow.value = false
            result.onSuccess { apkFile ->
                val app = getApplication<Application>()
                val uri: Uri = FileProvider.getUriForFile(app, "${app.packageName}.fileprovider", apkFile)
                val intent = Intent(Intent.ACTION_VIEW).apply {
                    setDataAndType(uri, "application/vnd.android.package-archive")
                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                onInstallIntentReady(intent)
            }.onFailure { err ->
                toastMessageFlow.value = err.message ?: "APK download failed"
            }
        }
    }

    fun setWeightUnit(unit: WeightUnit) {
        viewModelScope.launch { settingsStore.setWeightUnit(unit) }
    }

    fun setRestOverride(seconds: Int) {
        viewModelScope.launch { settingsStore.setRestTimerOverride(seconds) }
    }

    fun setWeeklyCadence(cadence: WeeklyCadence) {
        viewModelScope.launch { settingsStore.setWeeklyCadence(cadence) }
    }

    private suspend fun buildInitialSets(exercise: Exercise): Pair<List<LoggedSetDraft>, PreviousExercisePerformance?> {
        val prevLogs = workoutLogDao.getLastSessionSetsForExercise(exercise.id)
        val defaultReps = defaultRepsFromRange(exercise.repRange)
        if (prevLogs.isNotEmpty()) {
            val prevPerf = PreviousExercisePerformance(
                exerciseId = exercise.id,
                sets = prevLogs.map { PreviousSetRecord(it.setNumber, it.weight, it.reps) },
                lastPerformedAtMillis = prevLogs.first().completedAtMillis,
            )
            val setCount = maxOf(exercise.defaultSets, prevLogs.size)
            val drafts = (1..setCount).map { setNum ->
                val match = prevLogs.getOrNull(setNum - 1) ?: prevLogs.last()
                val weightStr = if (match.weight == 0.0) {
                    ""
                } else if (match.weight % 1.0 == 0.0) {
                    match.weight.toInt().toString()
                } else {
                    match.weight.toString()
                }
                LoggedSetDraft(
                    setNumber = setNum,
                    weightText = weightStr,
                    repsText = if (match.reps > 0) match.reps.toString() else defaultReps,
                    completed = false,
                )
            }
            return drafts to prevPerf
        }
        val drafts = (1..exercise.defaultSets).map { setNum ->
            LoggedSetDraft(
                setNumber = setNum,
                weightText = "",
                repsText = defaultReps,
                completed = false,
            )
        }
        return drafts to null
    }

    private fun defaultRepsFromRange(range: String?): String {
        if (range.isNullOrBlank()) return "10"
        return Regex("\\d+").find(range)?.value ?: "10"
    }

    private data class InteractionSnapshot(
        val tab: ObsidianTab,
        val manualPlan: PlannedWorkoutConfig?,
        val session: ActiveSessionState?,
        val prevPerf: PreviousExercisePerformance?,
        val restRemaining: Int,
        val restTotal: Int,
    )
}

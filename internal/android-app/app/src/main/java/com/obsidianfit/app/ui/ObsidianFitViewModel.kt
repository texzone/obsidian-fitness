package com.obsidianfit.app.ui

import android.app.Application
import android.content.Intent
import android.net.Uri
import androidx.core.content.FileProvider
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.obsidianfit.app.data.local.ActiveSessionDraftEntity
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
import com.obsidianfit.app.data.model.EffortFeel
import com.obsidianfit.app.data.model.Exercise
import com.obsidianfit.app.data.model.ExercisePrStats
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.MuscleGroupInfo
import com.obsidianfit.app.data.model.MuscleRecoveryStatus
import com.obsidianfit.app.data.model.PreviousExercisePerformance
import com.obsidianfit.app.data.model.PreviousSetRecord
import com.obsidianfit.app.data.model.ProgressionDirection
import com.obsidianfit.app.data.model.ProgressionSuggestion
import com.obsidianfit.app.data.model.SessionDetailData
import com.obsidianfit.app.data.model.SessionExerciseDetail
import com.obsidianfit.app.data.model.SessionSetDetail
import com.obsidianfit.app.data.model.WeeklyCadence
import com.obsidianfit.app.data.model.WeightUnit
import com.obsidianfit.app.data.model.WorkoutHistorySummary
import com.obsidianfit.app.data.model.WorkoutSplit
import com.obsidianfit.app.data.sync.CatalogSyncEngine
import com.obsidianfit.app.data.sync.SyncOutcome
import com.obsidianfit.app.domain.ActiveSessionDraftCodec
import com.obsidianfit.app.domain.ActiveSessionState
import com.obsidianfit.app.domain.CompletedExerciseRecord
import com.obsidianfit.app.domain.LoggedSetDraft
import com.obsidianfit.app.domain.ProgressionEngine
import com.obsidianfit.app.domain.SessionPhase
import com.obsidianfit.app.domain.SplitRecommendationEngine
import com.obsidianfit.app.domain.WallClockRestTimer
import com.obsidianfit.app.domain.WorkoutSelectionEngine
import com.obsidianfit.app.ui.components.ObsidianTab
import com.obsidianfit.app.ui.screens.PlannedWorkoutConfig
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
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
    val currentProgression: ProgressionSuggestion? = null,
    val exercisePrStats: Map<String, ExercisePrStats> = emptyMap(),
    val sessionPrCount: Int = 0,
    val history: List<WorkoutHistorySummary> = emptyList(),
    val selectedSessionDetail: SessionDetailData? = null,
    val settings: AppSettings = AppSettings(),
    val syncedVideosCount: Int = 0,
    val isSyncing: Boolean = false,
    val syncBanner: String? = null,
    val toastMessage: String? = null,
    val restRemainingSeconds: Int = 0,
    val restTotalSeconds: Int = 0,
    val restFinishedEventNonce: Int = 0,
)

class ObsidianFitViewModel(application: Application) : AndroidViewModel(application) {
    private val db = ObsidianFitDatabase.getInstance(application)
    private val catalogDao = db.catalogDao()
    private val preferenceDao = db.preferenceDao()
    private val workoutLogDao = db.workoutLogDao()
    private val draftDao = db.activeSessionDraftDao()
    private val settingsStore = SettingsDataStore(application)
    val mediaResolver = MediaResolver(application)
    private val syncEngine = CatalogSyncEngine(application, catalogDao, settingsStore, mediaResolver)
    private val selectionEngine = WorkoutSelectionEngine()
    private val progressionEngine = ProgressionEngine(selectionEngine)
    private val splitEngine = SplitRecommendationEngine()
    private val wallClockRestTimer = WallClockRestTimer()

    private val selectedTabFlow = MutableStateFlow(ObsidianTab.TODAY)
    private val manualPlanFlow = MutableStateFlow<PlannedWorkoutConfig?>(null)
    private val activeSessionFlow = MutableStateFlow<ActiveSessionState?>(null)
    private val previousPerfFlow = MutableStateFlow<PreviousExercisePerformance?>(null)
    private val selectedSessionDetailFlow = MutableStateFlow<SessionDetailData?>(null)
    private val isSyncingFlow = MutableStateFlow(false)
    private val syncBannerFlow = MutableStateFlow<String?>(null)
    private val toastMessageFlow = MutableStateFlow<String?>(null)
    private val restTimerFlow = MutableStateFlow(0 to 0)
    private val restFinishedNonceFlow = MutableStateFlow(0)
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
        selectedSessionDetailFlow,
        restFinishedNonceFlow,
    ) { syncing, banner, toast, sessionDetail, restDoneNonce ->
        StatusSnapshot(syncing, banner, toast, sessionDetail, restDoneNonce)
    }

    val uiState: StateFlow<ObsidianFitUiState> = combine(
        catalogCombinedFlow,
        historyAndSettingsFlow,
        interactionFlow,
        statusFlow,
    ) { (groups, splits, exercises), (sessions, setLogs, settings), interaction, status ->
        val now = System.currentTimeMillis()
        val recovery = splitEngine.computeRecoveryStatuses(groups, sessions, now, setLogs)
        val groupNames = groups.associate { it.id to it.name }
        val prStatsMap = progressionEngine.computePrStats(setLogs)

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
            val completedAt = s.completedAtMillis ?: s.startedAtMillis
            val computedMinutes = if (s.durationMinutes > 0) {
                s.durationMinutes
            } else {
                ((completedAt - s.startedAtMillis).coerceAtLeast(60_000L) / 60_000L).toInt().coerceAtLeast(1)
            }
            WorkoutHistorySummary(
                sessionId = s.sessionId,
                startedAtMillis = s.startedAtMillis,
                completedAtMillis = completedAt,
                splitName = s.splitName,
                group1Id = s.group1Id,
                group2Id = s.group2Id,
                totalExercises = logs.map { it.exerciseId }.distinct().size,
                totalSets = logs.size,
                totalVolume = logs.sumOf { it.weight * it.reps },
                durationMinutes = computedMinutes,
            )
        }

        val freshExercisesById = exercises.associateBy { it.id }
        val syncedSession = interaction.session?.let { active ->
            val updatedCurrent = active.currentExercise?.let { freshExercisesById[it.id] ?: it }
            active.copy(currentExercise = updatedCurrent)
        }

        val currentProgression = syncedSession?.currentExercise?.let { currentEx ->
            progressionEngine.evaluateExerciseProgression(
                exercise = currentEx,
                sets = syncedSession.currentSets,
                weightUnit = settings.weightUnit,
                effortFeel = syncedSession.currentEffortFeel,
                priorPr = prStatsMap[currentEx.id],
            )
        }

        val sessionPrCount = syncedSession?.completedExercises?.count { rec ->
            val sug = progressionEngine.evaluateExerciseProgression(
                exercise = rec.exercise,
                sets = rec.sets,
                weightUnit = settings.weightUnit,
                effortFeel = rec.effortFeel,
                priorPr = prStatsMap[rec.exercise.id],
            )
            sug?.isPr == true
        } ?: 0

        ObsidianFitUiState(
            selectedTab = interaction.tab,
            muscleGroups = groups,
            splits = splits,
            exercises = exercises,
            recoveryStatuses = recovery,
            plannedWorkout = interaction.manualPlan ?: defaultPlan,
            activeSession = syncedSession,
            currentPreviousPerformance = interaction.prevPerf,
            currentProgression = currentProgression,
            exercisePrStats = prStatsMap,
            sessionPrCount = sessionPrCount,
            history = history,
            selectedSessionDetail = status.selectedSessionDetail,
            settings = settings,
            syncedVideosCount = mediaResolver.countAvailableVideos(exercises.map { it.id }),
            isSyncing = status.isSyncing,
            syncBanner = status.syncBanner,
            toastMessage = status.toastMessage,
            restRemainingSeconds = interaction.restRemaining,
            restTotalSeconds = interaction.restTotal,
            restFinishedEventNonce = status.restFinishedNonce,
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
            restoreDraftSessionIfPresent()
            val settings = settingsStore.getCurrentSettings()
            if (settings.syncManifestUrl.isNotBlank()) {
                checkForUpdates(settings.syncManifestUrl, settings.syncAccessToken, silentIfUpToDate = true)
            }
        }
    }

    private suspend fun restoreDraftSessionIfPresent() {
        val draft = withContext(Dispatchers.IO) { draftDao.getDraft() } ?: return
        val allEntities = withContext(Dispatchers.IO) { catalogDao.getAllExercises() }
        val prefs = withContext(Dispatchers.IO) { preferenceDao.getAllPreferences() }
            .associate { it.exerciseId to ExercisePreference.fromString(it.preference) }
        val exercisesById = allEntities.associate { entity ->
            entity.id to entity.toDomain(prefs[entity.id] ?: ExercisePreference.NEUTRAL)
        }
        val restored = ActiveSessionDraftCodec.decode(draft.payloadJson, exercisesById)
        if (restored != null) {
            activeSessionFlow.value = restored
            restored.currentExercise?.let { ex ->
                val (_, prevPerf) = buildInitialSets(ex, restored.completedExercises, uiState.value.settings.weightUnit)
                previousPerfFlow.value = prevPerf
            }
            toastMessageFlow.value = "Resumed your in-progress workout"
        } else {
            withContext(Dispatchers.IO) { draftDao.clearDraft() }
        }
    }

    private fun persistDraft(session: ActiveSessionState?) {
        viewModelScope.launch(Dispatchers.IO) {
            if (session == null) {
                draftDao.clearDraft()
            } else {
                val encoded = ActiveSessionDraftCodec.encode(session)
                draftDao.saveDraft(ActiveSessionDraftEntity(id = 1, payloadJson = encoded, updatedAtMillis = System.currentTimeMillis()))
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
            rationale = "Custom sequential pair: finish all $count1 $g1Name exercises first, then shift cleanly into $count2 $g2Name exercises. You can keep adding exercises anytime.",
            isRecommended = false,
        )
    }

    fun applySingleMuscleFocus(groupId: String, count: Int = 3) {
        val groupNames = uiState.value.muscleGroups.associate { it.id to it.name }
        val gName = groupNames[groupId] ?: groupId
        manualPlanFlow.value = PlannedWorkoutConfig(
            splitId = null,
            title = "$gName Focus",
            subtitle = "Single Muscle Focus",
            block1GroupId = groupId,
            block1GroupName = gName,
            block1Count = count.coerceIn(1, 12),
            block2GroupId = "",
            block2GroupName = "",
            block2Count = 0,
            estimatedMinutes = count.coerceIn(1, 12) * 8 + 4,
            rationale = "Focused $gName session — start with $count exercises and tap + Continue anytime to keep doing more $gName rounds.",
            isRecommended = false,
        )
        toastMessageFlow.value = "$gName Focus ready — tap Start whenever you're set"
    }

    fun startPlannedWorkout() {
        val state = uiState.value
        val plan = state.plannedWorkout ?: return
        viewModelScope.launch {
            val allExercises = state.exercises
            val (effectiveB1, note1) = selectionEngine.effectiveBlockTarget(allExercises, plan.block1GroupId, plan.block1Count)
            val isSingleMuscle = plan.isSingleMuscleFocus
            val effectiveB2 = if (isSingleMuscle) {
                0
            } else {
                selectionEngine.effectiveBlockTarget(allExercises, plan.block2GroupId, plan.block2Count).first.coerceAtLeast(1)
            }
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

            val (drafts, prevPerf) = buildInitialSets(firstExercise, emptyList(), state.settings.weightUnit)
            previousPerfFlow.value = prevPerf
            val newSession = ActiveSessionState(
                sessionId = UUID.randomUUID().toString(),
                splitName = if (isSingleMuscle) {
                    "${plan.block1GroupName} Focus"
                } else {
                    "${plan.block1GroupName} & ${plan.block2GroupName}"
                },
                startedAtMillis = System.currentTimeMillis(),
                block1GroupId = plan.block1GroupId,
                block1GroupName = plan.block1GroupName,
                block1TargetCount = effectiveB1.coerceAtLeast(1),
                block2GroupId = if (isSingleMuscle) "" else plan.block2GroupId,
                block2GroupName = if (isSingleMuscle) "" else plan.block2GroupName,
                block2TargetCount = effectiveB2,
                phase = SessionPhase.BLOCK_1,
                currentExercise = firstExercise,
                currentSets = drafts,
                currentEffortFeel = null,
                requiredExpansionNote = note1,
            )
            activeSessionFlow.value = newSession
            persistDraft(newSession)
            selectedTabFlow.value = ObsidianTab.WORKOUT
        }
    }

    fun updateSetWeight(index: Int, value: String) {
        var updatedSession: ActiveSessionState? = null
        activeSessionFlow.update { session ->
            session ?: return@update null
            val updated = session.currentSets.mapIndexed { i, draft ->
                if (i == index) draft.copy(weightText = value) else draft
            }
            session.copy(currentSets = updated).also { updatedSession = it }
        }
        persistDraft(updatedSession)
    }

    fun applyWeightToRemainingSets(fromIndex: Int, value: String) {
        var updatedSession: ActiveSessionState? = null
        activeSessionFlow.update { session ->
            session ?: return@update null
            val updated = session.currentSets.mapIndexed { i, draft ->
                if (i == fromIndex || (i > fromIndex && !draft.completed)) {
                    draft.copy(weightText = value)
                } else {
                    draft
                }
            }
            session.copy(currentSets = updated).also { updatedSession = it }
        }
        persistDraft(updatedSession)
    }

    fun updateSetReps(index: Int, value: String) {
        var updatedSession: ActiveSessionState? = null
        activeSessionFlow.update { session ->
            session ?: return@update null
            val updated = session.currentSets.mapIndexed { i, draft ->
                if (i == index) draft.copy(repsText = value) else draft
            }
            session.copy(currentSets = updated).also { updatedSession = it }
        }
        persistDraft(updatedSession)
    }

    fun toggleSetComplete(index: Int) {
        val current = activeSessionFlow.value ?: return
        val target = current.currentSets.getOrNull(index) ?: return
        val nowCompleted = !target.completed
        var updatedSession: ActiveSessionState? = null
        activeSessionFlow.update { session ->
            session ?: return@update null
            val updated = session.currentSets.mapIndexed { i, draft ->
                if (i == index) draft.copy(completed = nowCompleted) else draft
            }
            session.copy(currentSets = updated).also { updatedSession = it }
        }
        persistDraft(updatedSession)
        if (nowCompleted) {
            val overrideSec = uiState.value.settings.restTimerOverrideSeconds
            val restSec = if (overrideSec > 0) overrideSec else (current.currentExercise?.restSeconds ?: 60)
            startRestTimer(restSec)
        }
    }

    fun setCurrentEffortFeel(feel: EffortFeel?) {
        var updatedSession: ActiveSessionState? = null
        activeSessionFlow.update { session ->
            session ?: return@update null
            val next = if (session.currentEffortFeel == feel) null else feel
            session.copy(currentEffortFeel = next).also { updatedSession = it }
        }
        persistDraft(updatedSession)
    }

    fun addSet() {
        var updatedSession: ActiveSessionState? = null
        activeSessionFlow.update { session ->
            session ?: return@update null
            val last = session.currentSets.lastOrNull()
            val next = LoggedSetDraft(
                setNumber = session.currentSets.size + 1,
                weightText = last?.weightText.orEmpty(),
                repsText = last?.repsText ?: defaultRepsFromRange(session.currentExercise?.repRange),
                completed = false,
            )
            session.copy(currentSets = session.currentSets + next).also { updatedSession = it }
        }
        persistDraft(updatedSession)
    }

    fun removeSet() {
        var updatedSession: ActiveSessionState? = null
        activeSessionFlow.update { session ->
            session ?: return@update null
            if (session.currentSets.size <= 1) return@update session
            session.copy(currentSets = session.currentSets.dropLast(1)).also { updatedSession = it }
        }
        persistDraft(updatedSession)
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
                allowRepeatRound = true,
                avoidExerciseId = currentEx.id,
                preferredTargetMuscle = currentEx.targetMuscle,
                avoidEquipment = currentEx.equipment,
            )
            if (replacement == null) {
                toastMessageFlow.value = "No other ${active.activeGroupName} exercises available to swap"
                return@launch
            }
            val (drafts, prevPerf) = buildInitialSets(replacement, active.completedExercises, uiState.value.settings.weightUnit)
            previousPerfFlow.value = prevPerf
            skipRestTimer()
            val updated = active.copy(
                currentExercise = replacement,
                currentSets = drafts,
                currentEffortFeel = null,
                skippedInBlockIds = updatedSkipped,
            )
            activeSessionFlow.value = updated
            persistDraft(updated)
            if (bannedId == null &&
                !currentEx.targetMuscle.isNullOrBlank() &&
                replacement.targetMuscle.equals(currentEx.targetMuscle, ignoreCase = true) &&
                !replacement.equipment.equals(currentEx.equipment, ignoreCase = true)
            ) {
                toastMessageFlow.value = "Swapped to ${replacement.equipment.replace('-', ' ')} alternative for ${replacement.targetMuscle}"
            }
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
                effortFeel = active.currentEffortFeel,
            )
            val updatedCompleted = active.completedExercises + completedRecord
            val newB1Count = if (active.phase == SessionPhase.BLOCK_1) active.block1CompletedCount + 1 else active.block1CompletedCount
            val newB2Count = if (active.phase == SessionPhase.BLOCK_2) active.block2CompletedCount + 1 else active.block2CompletedCount

            if (active.phase == SessionPhase.BONUS) {
                val updated = active.copy(
                    phase = SessionPhase.COMPLETED,
                    currentExercise = null,
                    currentSets = emptyList(),
                    currentEffortFeel = null,
                    completedExercises = updatedCompleted,
                )
                activeSessionFlow.value = updated
                persistDraft(updated)
                return@launch
            }
            if (active.phase == SessionPhase.BLOCK_1 && newB1Count >= active.block1TargetCount) {
                val nextPhase = if (active.isSingleMuscleFocus || active.block2CompletedCount > 0) {
                    SessionPhase.COMPLETED
                } else {
                    SessionPhase.BLOCK_TRANSITION
                }
                val updated = active.copy(
                    phase = nextPhase,
                    currentExercise = null,
                    currentSets = emptyList(),
                    currentEffortFeel = null,
                    completedExercises = updatedCompleted,
                    block1CompletedCount = newB1Count,
                )
                activeSessionFlow.value = updated
                persistDraft(updated)
                return@launch
            }
            if (active.phase == SessionPhase.BLOCK_2 && newB2Count >= active.block2TargetCount) {
                val updated = active.copy(
                    phase = SessionPhase.COMPLETED,
                    currentExercise = null,
                    currentSets = emptyList(),
                    currentEffortFeel = null,
                    completedExercises = updatedCompleted,
                    block2CompletedCount = newB2Count,
                )
                activeSessionFlow.value = updated
                persistDraft(updated)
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
                allowRepeatRound = true,
                avoidExerciseId = currentEx.id,
            )

            if (nextEx == null) {
                val fallbackPhase = if (active.phase == SessionPhase.BLOCK_1 && !active.isSingleMuscleFocus && active.block2CompletedCount == 0) {
                    SessionPhase.BLOCK_TRANSITION
                } else {
                    SessionPhase.COMPLETED
                }
                val updated = active.copy(
                    phase = fallbackPhase,
                    currentExercise = null,
                    currentSets = emptyList(),
                    currentEffortFeel = null,
                    completedExercises = updatedCompleted,
                    block1CompletedCount = newB1Count,
                    block2CompletedCount = newB2Count,
                )
                activeSessionFlow.value = updated
                persistDraft(updated)
                return@launch
            }

            val (drafts, prevPerf) = buildInitialSets(nextEx, updatedCompleted, uiState.value.settings.weightUnit)
            previousPerfFlow.value = prevPerf
            val updated = active.copy(
                currentExercise = nextEx,
                currentSets = drafts,
                currentEffortFeel = null,
                completedExercises = updatedCompleted,
                block1CompletedCount = newB1Count,
                block2CompletedCount = newB2Count,
            )
            activeSessionFlow.value = updated
            persistDraft(updated)
        }
    }

    fun continueMuscleGroup(muscleGroupId: String) {
        val active = activeSessionFlow.value ?: return
        viewModelScope.launch {
            skipRestTimer()
            val allExercises = uiState.value.exercises
            val groupNames = uiState.value.muscleGroups.associate { it.id to it.name }
            val targetName = when (muscleGroupId) {
                active.block1GroupId -> active.block1GroupName
                active.block2GroupId -> active.block2GroupName
                else -> groupNames[muscleGroupId] ?: muscleGroupId
            }

            val completedIds = active.completedExerciseIds
            val unseenExists = allExercises.any {
                it.muscleGroupId == muscleGroupId &&
                    !it.deprecated &&
                    it.preference != ExercisePreference.BANNED &&
                    it.id !in completedIds
            }
            val lastIds = workoutLogDao.getLastSessionExerciseIdsForMuscleGroup(muscleGroupId).toSet()
            val nextEx = selectionEngine.drawNextExercise(
                allExercises = allExercises,
                activeMuscleGroupId = muscleGroupId,
                completedIds = completedIds,
                skippedIds = emptySet(),
                lastSessionExerciseIds = lastIds,
                isFirstInGroup = false,
                allowRepeatRound = true,
                avoidExerciseId = active.completedExercises.lastOrNull()?.exercise?.id,
            )

            if (nextEx == null) {
                toastMessageFlow.value = "All $targetName exercises are banned — unban one in Library."
                return@launch
            }

            val (drafts, prevPerf) = buildInitialSets(nextEx, active.completedExercises, uiState.value.settings.weightUnit)
            previousPerfFlow.value = prevPerf

            val updated = when {
                muscleGroupId == active.block1GroupId -> active.copy(
                    phase = SessionPhase.BLOCK_1,
                    block1TargetCount = maxOf(active.block1TargetCount, active.block1CompletedCount) + 1,
                    currentExercise = nextEx,
                    currentSets = drafts,
                    currentEffortFeel = null,
                    skippedInBlockIds = emptySet(),
                )
                !active.isSingleMuscleFocus && muscleGroupId == active.block2GroupId -> active.copy(
                    phase = SessionPhase.BLOCK_2,
                    block2TargetCount = maxOf(active.block2TargetCount, active.block2CompletedCount) + 1,
                    currentExercise = nextEx,
                    currentSets = drafts,
                    currentEffortFeel = null,
                    skippedInBlockIds = emptySet(),
                )
                else -> active.copy(
                    phase = SessionPhase.BONUS,
                    bonusGroupId = muscleGroupId,
                    bonusGroupName = targetName,
                    currentExercise = nextEx,
                    currentSets = drafts,
                    currentEffortFeel = null,
                    skippedInBlockIds = emptySet(),
                )
            }
            activeSessionFlow.value = updated
            persistDraft(updated)

            if (!unseenExists) {
                toastMessageFlow.value = "Fresh round of $targetName — keep pushing!"
            }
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
                val updated = active.copy(phase = SessionPhase.COMPLETED)
                activeSessionFlow.value = updated
                persistDraft(updated)
                return@launch
            }
            val (drafts, prevPerf) = buildInitialSets(firstB2, active.completedExercises, uiState.value.settings.weightUnit)
            previousPerfFlow.value = prevPerf
            val updated = active.copy(
                phase = SessionPhase.BLOCK_2,
                currentExercise = firstB2,
                currentSets = drafts,
                currentEffortFeel = null,
                skippedInBlockIds = emptySet(),
            )
            activeSessionFlow.value = updated
            persistDraft(updated)
        }
    }

    fun finishAndSaveSession() {
        val active = activeSessionFlow.value ?: return
        viewModelScope.launch {
            val completedAt = System.currentTimeMillis()
            val durationMinutes = ((completedAt - active.startedAtMillis).coerceAtLeast(60_000L) / 60_000L)
                .toInt()
                .coerceAtLeast(1)
            val sessionEntity = WorkoutSessionEntity(
                sessionId = active.sessionId,
                splitName = active.splitName,
                group1Id = active.block1GroupId,
                group2Id = if (active.block2CompletedCount > 0) active.block2GroupId else "",
                group1TargetCount = active.block1CompletedCount.coerceAtLeast(active.block1TargetCount),
                group2TargetCount = active.block2CompletedCount,
                startedAtMillis = active.startedAtMillis,
                completedAtMillis = completedAt,
                status = "COMPLETED",
                durationMinutes = durationMinutes,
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
                            effortFeel = rec.effortFeel?.name,
                        )
                    )
                }
            }
            workoutLogDao.saveCompletedSession(sessionEntity, logEntities)
            withContext(Dispatchers.IO) { draftDao.clearDraft() }
            skipRestTimer()
            activeSessionFlow.value = null
            manualPlanFlow.value = null
            selectedTabFlow.value = ObsidianTab.TODAY
            toastMessageFlow.value = "Session saved (${durationMinutes}m) — recovery timers updated"
        }
    }

    fun discardSession() {
        skipRestTimer()
        activeSessionFlow.value = null
        persistDraft(null)
        selectedTabFlow.value = ObsidianTab.TODAY
    }

    // --- Clickable Session History Detail ---

    fun openSessionDetail(summary: WorkoutHistorySummary) {
        viewModelScope.launch {
            val logs = withContext(Dispatchers.IO) { workoutLogDao.getSetsForSession(summary.sessionId) }
            val nameById = uiState.value.exercises.associate { it.id to it.name }
            val exercises = logs.groupBy { it.exerciseOrder to it.exerciseId }
                .entries
                .sortedBy { it.key.first }
                .map { (key, setLogs) ->
                    val exId = key.second
                    val orderedSets = setLogs.sortedBy { it.setNumber }.map {
                        SessionSetDetail(it.setNumber, it.weight, it.reps)
                    }
                    SessionExerciseDetail(
                        exerciseId = exId,
                        exerciseName = nameById[exId] ?: exId.replace('-', ' ').replaceFirstChar { it.uppercase() },
                        muscleGroupId = setLogs.first().muscleGroupId,
                        sets = orderedSets,
                        maxWeight = orderedSets.maxOfOrNull { it.weight } ?: 0.0,
                        totalVolume = orderedSets.sumOf { it.weight * it.reps },
                        effortFeel = setLogs.firstNotNullOfOrNull { EffortFeel.fromString(it.effortFeel) },
                    )
                }
            selectedSessionDetailFlow.value = SessionDetailData(summary = summary, exercises = exercises)
        }
    }

    fun closeSessionDetail() {
        selectedSessionDetailFlow.value = null
    }

    // --- Wall-Clock Rest Timer ---

    private fun startRestTimer(seconds: Int) {
        val snap = wallClockRestTimer.start(seconds)
        restTimerFlow.value = snap.remainingSeconds to snap.totalSeconds
        launchRestTicker()
    }

    fun add15sToRestTimer() {
        val snap = wallClockRestTimer.addSeconds(15)
        restTimerFlow.value = snap.remainingSeconds to snap.totalSeconds
        launchRestTicker()
    }

    fun skipRestTimer() {
        restTimerJob?.cancel()
        wallClockRestTimer.skip()
        restTimerFlow.value = 0 to 0
    }

    fun refreshRestTimer() {
        val snap = wallClockRestTimer.snapshot()
        restTimerFlow.value = snap.remainingSeconds to snap.totalSeconds
        if (wallClockRestTimer.consumeJustFinished()) {
            restFinishedNonceFlow.update { it + 1 }
            restTimerJob?.cancel()
        } else if (snap.isActive && (restTimerJob == null || restTimerJob?.isActive != true)) {
            launchRestTicker()
        }
    }

    private fun launchRestTicker() {
        restTimerJob?.cancel()
        restTimerJob = viewModelScope.launch {
            while (true) {
                val snap = wallClockRestTimer.snapshot()
                restTimerFlow.value = snap.remainingSeconds to snap.totalSeconds
                if (wallClockRestTimer.consumeJustFinished()) {
                    restFinishedNonceFlow.update { it + 1 }
                    break
                }
                if (!snap.isActive) break
                delay(250L)
            }
        }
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

    private suspend fun buildInitialSets(
        exercise: Exercise,
        inSessionCompleted: List<CompletedExerciseRecord> = emptyList(),
        weightUnit: WeightUnit = WeightUnit.LB,
    ): Pair<List<LoggedSetDraft>, PreviousExercisePerformance?> {
        val prStats = uiState.value.exercisePrStats[exercise.id]
        val inSessionPrev = inSessionCompleted.lastOrNull { it.exercise.id == exercise.id }
        val defaultReps = defaultRepsFromRange(exercise.repRange)
        if (inSessionPrev != null && inSessionPrev.sets.isNotEmpty()) {
            val drafts = inSessionPrev.sets.mapIndexed { idx, s ->
                LoggedSetDraft(
                    setNumber = idx + 1,
                    weightText = s.weightText,
                    repsText = s.repsText.ifBlank { defaultReps },
                    completed = false,
                )
            }
            val prevPerf = PreviousExercisePerformance(
                exerciseId = exercise.id,
                sets = inSessionPrev.sets.mapIndexed { idx, s ->
                    PreviousSetRecord(idx + 1, s.weightText.toDoubleOrNull() ?: 0.0, s.repsText.toIntOrNull() ?: 0)
                },
                lastPerformedAtMillis = System.currentTimeMillis(),
                lastEffortFeel = inSessionPrev.effortFeel,
                bestWeight = prStats?.bestWeight ?: 0.0,
                bestSetVolume = prStats?.bestSetVolume ?: 0.0,
            )
            return drafts to prevPerf
        }

        val prevLogs = workoutLogDao.getLastSessionSetsForExercise(exercise.id)
        if (prevLogs.isNotEmpty()) {
            val suggestion = progressionEngine.computeNextSessionSuggestion(exercise, prevLogs, weightUnit)
            val bumpedWeight = if (suggestion?.direction == ProgressionDirection.LEVEL_UP) {
                suggestion.suggestedWeight
            } else {
                null
            }
            val (lowerRep, _) = progressionEngine.parseRepRange(exercise.repRange)
            val prevPerf = PreviousExercisePerformance(
                exerciseId = exercise.id,
                sets = prevLogs.map { PreviousSetRecord(it.setNumber, it.weight, it.reps) },
                lastPerformedAtMillis = prevLogs.first().completedAtMillis,
                lastEffortFeel = prevLogs.firstNotNullOfOrNull { EffortFeel.fromString(it.effortFeel) },
                suggestedWeight = bumpedWeight,
                suggestionHeadline = if (bumpedWeight != null) suggestion?.headline else null,
                bestWeight = prStats?.bestWeight ?: 0.0,
                bestSetVolume = prStats?.bestSetVolume ?: 0.0,
            )
            val setCount = maxOf(exercise.defaultSets, prevLogs.size)
            val drafts = (1..setCount).map { setNum ->
                val match = prevLogs.getOrNull(setNum - 1) ?: prevLogs.last()
                val weightToUse = bumpedWeight ?: match.weight
                val weightStr = if (weightToUse <= 0.0) "" else ProgressionEngine.formatWeight(weightToUse)
                val repsStr = if (bumpedWeight != null) {
                    lowerRep.toString()
                } else if (match.reps > 0) {
                    match.reps.toString()
                } else {
                    defaultReps
                }
                LoggedSetDraft(
                    setNumber = setNum,
                    weightText = weightStr,
                    repsText = repsStr,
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

    private data class StatusSnapshot(
        val isSyncing: Boolean,
        val syncBanner: String?,
        val toastMessage: String?,
        val selectedSessionDetail: SessionDetailData?,
        val restFinishedNonce: Int,
    )
}

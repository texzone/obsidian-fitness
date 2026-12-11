package com.obsidianfit.app.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import androidx.room.Transaction
import kotlinx.coroutines.flow.Flow

@Dao
interface CatalogDao {
    @Query("SELECT * FROM muscle_groups ORDER BY sortOrder ASC")
    fun observeMuscleGroups(): Flow<List<MuscleGroupEntity>>

    @Query("SELECT * FROM muscle_groups ORDER BY sortOrder ASC")
    suspend fun getMuscleGroups(): List<MuscleGroupEntity>

    @Query("SELECT * FROM splits ORDER BY dayNumber ASC")
    fun observeSplits(): Flow<List<SplitEntity>>

    @Query("SELECT * FROM splits ORDER BY dayNumber ASC")
    suspend fun getSplits(): List<SplitEntity>

    @Query("SELECT * FROM exercises WHERE deprecated = 0 ORDER BY name ASC")
    fun observeActiveExercises(): Flow<List<ExerciseEntity>>

    @Query("SELECT * FROM exercises")
    suspend fun getAllExercises(): List<ExerciseEntity>

    @Query("SELECT COUNT(*) FROM exercises WHERE deprecated = 0")
    suspend fun countActiveExercises(): Int

    @Query("SELECT COUNT(*) FROM exercises WHERE deprecated = 0 AND targetMuscle != '' AND mechanic != ''")
    suspend fun countEnrichedExercises(): Int

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertMuscleGroups(items: List<MuscleGroupEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertSplits(items: List<SplitEntity>)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertExercises(items: List<ExerciseEntity>)

    @Transaction
    suspend fun replaceCatalogContent(
        muscleGroups: List<MuscleGroupEntity>,
        splits: List<SplitEntity>,
        exercises: List<ExerciseEntity>,
    ) {
        if (muscleGroups.isNotEmpty()) upsertMuscleGroups(muscleGroups)
        if (splits.isNotEmpty()) upsertSplits(splits)
        if (exercises.isNotEmpty()) upsertExercises(exercises)
    }
}

@Dao
interface PreferenceDao {
    @Query("SELECT * FROM exercise_preferences")
    fun observePreferences(): Flow<List<ExercisePreferenceEntity>>

    @Query("SELECT * FROM exercise_preferences")
    suspend fun getAllPreferences(): List<ExercisePreferenceEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertPreference(entity: ExercisePreferenceEntity)

    @Query("DELETE FROM exercise_preferences WHERE exerciseId = :exerciseId")
    suspend fun deletePreference(exerciseId: String)
}

@Dao
interface WorkoutLogDao {
    @Query("SELECT * FROM workout_sessions WHERE status = 'COMPLETED' ORDER BY completedAtMillis DESC")
    fun observeCompletedSessions(): Flow<List<WorkoutSessionEntity>>

    @Query("SELECT * FROM workout_sessions WHERE status = 'COMPLETED' ORDER BY completedAtMillis DESC")
    suspend fun getCompletedSessions(): List<WorkoutSessionEntity>

    @Query("SELECT * FROM workout_set_logs ORDER BY completedAtMillis DESC")
    fun observeAllSetLogs(): Flow<List<WorkoutSetLogEntity>>

    @Query("SELECT * FROM workout_set_logs WHERE sessionId = :sessionId ORDER BY exerciseOrder ASC, setNumber ASC")
    suspend fun getSetsForSession(sessionId: String): List<WorkoutSetLogEntity>

    @Query(
        """
        SELECT * FROM workout_set_logs
        WHERE exerciseId = :exerciseId
        AND sessionId = (
            SELECT sessionId FROM workout_set_logs
            WHERE exerciseId = :exerciseId
            ORDER BY completedAtMillis DESC
            LIMIT 1
        )
        ORDER BY setNumber ASC
        """
    )
    suspend fun getLastSessionSetsForExercise(exerciseId: String): List<WorkoutSetLogEntity>

    @Query(
        """
        SELECT DISTINCT exerciseId FROM workout_set_logs
        WHERE muscleGroupId = :muscleGroupId
        AND sessionId = (
            SELECT sessionId FROM workout_set_logs
            WHERE muscleGroupId = :muscleGroupId
            ORDER BY completedAtMillis DESC
            LIMIT 1
        )
        """
    )
    suspend fun getLastSessionExerciseIdsForMuscleGroup(muscleGroupId: String): List<String>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertSession(session: WorkoutSessionEntity)

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun insertSetLogs(logs: List<WorkoutSetLogEntity>)

    @Transaction
    suspend fun saveCompletedSession(
        session: WorkoutSessionEntity,
        logs: List<WorkoutSetLogEntity>,
    ) {
        upsertSession(session)
        if (logs.isNotEmpty()) {
            insertSetLogs(logs)
        }
    }
}

@Dao
interface ActiveSessionDraftDao {
    @Query("SELECT * FROM active_session_draft WHERE id = 1 LIMIT 1")
    suspend fun getDraft(): ActiveSessionDraftEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun saveDraft(draft: ActiveSessionDraftEntity)

    @Query("DELETE FROM active_session_draft")
    suspend fun clearDraft()
}

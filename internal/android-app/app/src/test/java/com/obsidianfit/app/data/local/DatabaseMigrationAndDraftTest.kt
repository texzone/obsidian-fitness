package com.obsidianfit.app.data.local

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import androidx.room.Room
import androidx.test.core.app.ApplicationProvider
import com.obsidianfit.app.data.local.CatalogMappers.toEntity
import com.obsidianfit.app.data.media.MediaResolver
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.SeedCatalogDto
import com.obsidianfit.app.data.sync.CatalogSyncEngine
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class DatabaseMigrationAndDraftTest {

    private val dbName = "obsidian_fit_migration_test.db"
    private val v11DbName = "obsidian_fit_v11_upgrade_test.db"

    @After
    fun cleanup() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.deleteDatabase(dbName)
        context.deleteDatabase(v11DbName)
    }

    @Test
    fun migration1To2PreservesUserHistoryAndPreferencesAndUpsertsTo200Exercises() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.deleteDatabase(dbName)
        val dbFile: File = context.getDatabasePath(dbName)
        dbFile.parentFile?.mkdirs()

        // Create the EXACT v1.0.0 / v1.0.1 SQLite schema on disk with real user history & preferences
        val rawDb = SQLiteDatabase.openOrCreateDatabase(dbFile, null)
        rawDb.execSQL("PRAGMA user_version = 1")
        rawDb.execSQL(
            "CREATE TABLE IF NOT EXISTS `muscle_groups` (`id` TEXT NOT NULL, `name` TEXT NOT NULL, `shortDescription` TEXT NOT NULL, `recommendedExercisesPerSession` INTEGER NOT NULL, `anatomyZonesJson` TEXT NOT NULL, `sortOrder` INTEGER NOT NULL, PRIMARY KEY(`id`))"
        )
        rawDb.execSQL(
            "CREATE TABLE IF NOT EXISTS `splits` (`id` TEXT NOT NULL, `dayNumber` INTEGER NOT NULL, `name` TEXT NOT NULL, `shortLabel` TEXT NOT NULL, `block1GroupId` TEXT NOT NULL, `block1Count` INTEGER NOT NULL, `block2GroupId` TEXT NOT NULL, `block2Count` INTEGER NOT NULL, `rationale` TEXT NOT NULL, `estimatedMinutes` INTEGER NOT NULL, PRIMARY KEY(`id`))"
        )
        rawDb.execSQL(
            "CREATE TABLE IF NOT EXISTS `exercises` (`id` TEXT NOT NULL, `revision` INTEGER NOT NULL, `name` TEXT NOT NULL, `muscleGroupId` TEXT NOT NULL, `secondaryMusclesJson` TEXT NOT NULL, `equipment` TEXT NOT NULL, `difficulty` TEXT NOT NULL, `defaultSets` INTEGER NOT NULL, `repRange` TEXT NOT NULL, `restSeconds` INTEGER NOT NULL, `shortBlurb` TEXT NOT NULL, `formStepsJson` TEXT NOT NULL, `viewAngle` TEXT NOT NULL, `primaryAnatomyZonesJson` TEXT NOT NULL, `secondaryAnatomyZonesJson` TEXT NOT NULL, `videoUrl` TEXT NOT NULL, `videoTitle` TEXT NOT NULL, `videoChannel` TEXT NOT NULL, `mediaSha256` TEXT NOT NULL, `deprecated` INTEGER NOT NULL, PRIMARY KEY(`id`))"
        )
        rawDb.execSQL("CREATE INDEX IF NOT EXISTS `index_exercises_muscleGroupId` ON `exercises` (`muscleGroupId`)")
        rawDb.execSQL(
            "CREATE TABLE IF NOT EXISTS `exercise_preferences` (`exerciseId` TEXT NOT NULL, `preference` TEXT NOT NULL, `updatedAtMillis` INTEGER NOT NULL, PRIMARY KEY(`exerciseId`))"
        )
        rawDb.execSQL(
            "CREATE TABLE IF NOT EXISTS `workout_sessions` (`sessionId` TEXT NOT NULL, `splitName` TEXT NOT NULL, `group1Id` TEXT NOT NULL, `group2Id` TEXT NOT NULL, `group1TargetCount` INTEGER NOT NULL, `group2TargetCount` INTEGER NOT NULL, `startedAtMillis` INTEGER NOT NULL, `completedAtMillis` INTEGER, `status` TEXT NOT NULL, PRIMARY KEY(`sessionId`))"
        )
        rawDb.execSQL(
            "CREATE TABLE IF NOT EXISTS `workout_set_logs` (`logId` INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, `sessionId` TEXT NOT NULL, `exerciseId` TEXT NOT NULL, `muscleGroupId` TEXT NOT NULL, `exerciseOrder` INTEGER NOT NULL, `setNumber` INTEGER NOT NULL, `weight` REAL NOT NULL, `reps` INTEGER NOT NULL, `completedAtMillis` INTEGER NOT NULL, FOREIGN KEY(`sessionId`) REFERENCES `workout_sessions`(`sessionId`) ON UPDATE NO ACTION ON DELETE CASCADE )"
        )
        rawDb.execSQL("CREATE INDEX IF NOT EXISTS `index_workout_set_logs_sessionId` ON `workout_set_logs` (`sessionId`)")
        rawDb.execSQL("CREATE INDEX IF NOT EXISTS `index_workout_set_logs_exerciseId_completedAtMillis` ON `workout_set_logs` (`exerciseId`, `completedAtMillis`)")
        rawDb.execSQL("CREATE INDEX IF NOT EXISTS `index_workout_set_logs_muscleGroupId_completedAtMillis` ON `workout_set_logs` (`muscleGroupId`, `completedAtMillis`)")

        rawDb.execSQL(
            """
            INSERT INTO exercises VALUES (
                'machine-chest-press', 1, 'Seated Chest Press Machine', 'chest', '["triceps"]',
                'machine', 'beginner', 3, '10-12', 60, 'Push cleanly', '["Step 1"]', 'front',
                '["pectoralis_major_sternal"]', '[]', '', '', '', '', 0
            )
            """.trimIndent()
        )
        rawDb.execSQL("INSERT INTO exercise_preferences VALUES ('machine-chest-press', 'REQUIRED', 1700000000000)")
        rawDb.execSQL("INSERT INTO exercise_preferences VALUES ('pec-deck-chest-fly', 'BANNED', 1700000000000)")
        rawDb.execSQL(
            """
            INSERT INTO workout_sessions VALUES (
                'v1-session-1', 'Chest & Triceps', 'chest', 'triceps', 3, 2,
                1700000000000, 1700002400000, 'COMPLETED'
            )
            """.trimIndent()
        )
        rawDb.execSQL(
            "INSERT INTO workout_set_logs (sessionId, exerciseId, muscleGroupId, exerciseOrder, setNumber, weight, reps, completedAtMillis) VALUES ('v1-session-1', 'machine-chest-press', 'chest', 0, 1, 135.0, 12, 1700001000000)"
        )
        rawDb.execSQL(
            "INSERT INTO workout_set_logs (sessionId, exerciseId, muscleGroupId, exerciseOrder, setNumber, weight, reps, completedAtMillis) VALUES ('v1-session-1', 'machine-chest-press', 'chest', 0, 2, 135.0, 12, 1700001500000)"
        )
        rawDb.close()

        val migratedDb = Room.databaseBuilder(context, ObsidianFitDatabase::class.java, dbName)
            .addMigrations(ObsidianFitDatabase.MIGRATION_1_2)
            .allowMainThreadQueries()
            .build()

        try {
            val prefs = migratedDb.preferenceDao().getAllPreferences().associate { it.exerciseId to it.preference }
            assertEquals(ExercisePreference.REQUIRED.name, prefs["machine-chest-press"])
            assertEquals(ExercisePreference.BANNED.name, prefs["pec-deck-chest-fly"])

            val sessions = migratedDb.workoutLogDao().getCompletedSessions()
            assertEquals(1, sessions.size)
            assertEquals("v1-session-1", sessions[0].sessionId)

            val sets = migratedDb.workoutLogDao().getSetsForSession("v1-session-1")
            assertEquals(2, sets.size)
            assertEquals(135.0, sets[0].weight, 0.001)
            assertNull(sets[0].effortFeel)

            migratedDb.activeSessionDraftDao().saveDraft(
                ActiveSessionDraftEntity(
                    id = 1,
                    payloadJson = """{"sessionId":"in-progress-99"}""",
                    updatedAtMillis = 1_765_400_000_000L,
                )
            )
            assertNotNull(migratedDb.activeSessionDraftDao().getDraft())
            migratedDb.activeSessionDraftDao().clearDraft()
            assertNull(migratedDb.activeSessionDraftDao().getDraft())

            val syncEngine = CatalogSyncEngine(
                context = context,
                catalogDao = migratedDb.catalogDao(),
                settingsStore = SettingsDataStore(context),
                mediaResolver = MediaResolver(context),
            )
            syncEngine.ensureSeedLoaded()
            val allExercises = migratedDb.catalogDao().getAllExercises()
            assertEquals(200, allExercises.size)
            assertTrue(allExercises.all { it.targetMuscle.isNotBlank() && it.mechanic.isNotBlank() })

            val prefsAfter = migratedDb.preferenceDao().getAllPreferences().associate { it.exerciseId to it.preference }
            assertEquals(ExercisePreference.REQUIRED.name, prefsAfter["machine-chest-press"])
            assertEquals(2, migratedDb.workoutLogDao().getSetsForSession("v1-session-1").size)
        } finally {
            migratedDb.close()
        }
    }

    @Test
    fun upgradingPopulatedV11DatabaseUpsertsTo200ExercisesWithoutLosingHistoryOrPreferences() = runBlocking {
        val context = ApplicationProvider.getApplicationContext<Context>()
        context.deleteDatabase(v11DbName)
        val db = Room.databaseBuilder(context, ObsidianFitDatabase::class.java, v11DbName)
            .addMigrations(ObsidianFitDatabase.MIGRATION_1_2)
            .allowMainThreadQueries()
            .build()

        try {
            // Seed the real 84-exercise v1.1.0 enriched catalog (simulating an existing v1.1.0 install)
            val v11Json = requireNotNull(javaClass.getResourceAsStream("/catalog-v1.1.0.json")) {
                "Expected v1.1.0 catalog test resource"
            }.bufferedReader().use { it.readText() }
            val v11Seed = Json { ignoreUnknownKeys = true }.decodeFromString<SeedCatalogDto>(v11Json)
            assertEquals(84, v11Seed.exercises.size)

            db.catalogDao().replaceCatalogContent(
                muscleGroups = v11Seed.muscleGroups.mapIndexed { idx, dto -> dto.toEntity(idx) },
                splits = v11Seed.splits.map { it.toEntity() },
                exercises = v11Seed.exercises.map { it.toEntity() },
            )
            assertEquals(84, db.catalogDao().countActiveExercises())
            assertEquals(84, db.catalogDao().countEnrichedExercises())

            // Populate user preferences + completed session + set logs + effortFeel
            db.preferenceDao().upsertPreference(
                ExercisePreferenceEntity("machine-chest-press", ExercisePreference.REQUIRED.name, 1_765_000_000_000L)
            )
            db.preferenceDao().upsertPreference(
                ExercisePreferenceEntity("wide-grip-lat-pulldown", ExercisePreference.FAVORITE.name, 1_765_000_000_000L)
            )
            db.preferenceDao().upsertPreference(
                ExercisePreferenceEntity("pec-deck-chest-fly", ExercisePreference.BANNED.name, 1_765_000_000_000L)
            )
            db.workoutLogDao().saveCompletedSession(
                WorkoutSessionEntity(
                    sessionId = "v11-session-1",
                    splitName = "Chest & Triceps",
                    group1Id = "chest",
                    group2Id = "triceps",
                    group1TargetCount = 3,
                    group2TargetCount = 2,
                    startedAtMillis = 1_765_100_000_000L,
                    completedAtMillis = 1_765_102_700_000L,
                    status = "COMPLETED",
                    durationMinutes = 45,
                ),
                listOf(
                    WorkoutSetLogEntity(0L, "v11-session-1", "machine-chest-press", "chest", 0, 1, 130.0, 12, 1_765_100_500_000L, "ON_TARGET"),
                    WorkoutSetLogEntity(0L, "v11-session-1", "machine-chest-press", "chest", 0, 2, 130.0, 12, 1_765_100_800_000L, "ON_TARGET"),
                    WorkoutSetLogEntity(0L, "v11-session-1", "machine-chest-press", "chest", 0, 3, 130.0, 12, 1_765_101_100_000L, "ON_TARGET"),
                ),
            )

            // Simulate v1.1.0 DataStore state (catalogVersion = 2, no v2 seed applied yet)
            val settingsStore = SettingsDataStore(context)
            settingsStore.recordSyncResult(
                versionLabel = "1.1.0",
                versionNumber = 2,
                etag = "\"v1.1.0\"",
                syncedAtMillis = 1_765_000_000_000L,
                notes = "v1.1.0 synced",
                appUpdate = null,
            )

            // Launch v1.2.0 ensureSeedLoaded() -> MUST upsert all 116 new exercises to reach 200!
            val syncEngine = CatalogSyncEngine(
                context = context,
                catalogDao = db.catalogDao(),
                settingsStore = settingsStore,
                mediaResolver = MediaResolver(context),
            )
            syncEngine.ensureSeedLoaded()

            val allAfter = db.catalogDao().getAllExercises()
            val byId = allAfter.associateBy { it.id }
            assertEquals(200, allAfter.size)
            assertEquals(200, db.catalogDao().countActiveExercises())
            assertEquals(200, db.catalogDao().countEnrichedExercises())

            // Verify all 84 v1.1 IDs still exist AND new v2 exercises are present
            for (v11Ex in v11Seed.exercises) {
                assertNotNull("Expected v1.1 exercise ${v11Ex.id} preserved", byId[v11Ex.id])
            }
            assertNotNull(byId["incline-barbell-bench-press"])
            assertNotNull(byId["barbell-back-squat"])
            assertNotNull(byId["hanging-leg-raise"])

            // Verify ALL user preferences & workout history & effortFeel survived 100% intact
            val prefsAfter = db.preferenceDao().getAllPreferences().associate { it.exerciseId to it.preference }
            assertEquals(ExercisePreference.REQUIRED.name, prefsAfter["machine-chest-press"])
            assertEquals(ExercisePreference.FAVORITE.name, prefsAfter["wide-grip-lat-pulldown"])
            assertEquals(ExercisePreference.BANNED.name, prefsAfter["pec-deck-chest-fly"])

            val sessionsAfter = db.workoutLogDao().getCompletedSessions()
            assertEquals(1, sessionsAfter.size)
            assertEquals(45, sessionsAfter[0].durationMinutes)
            val setsAfter = db.workoutLogDao().getSetsForSession("v11-session-1")
            assertEquals(3, setsAfter.size)
            assertEquals(130.0, setsAfter[0].weight, 0.001)
            assertEquals("ON_TARGET", setsAfter[0].effortFeel)

            // Verify DataStore updated to v2.0.0 (catalogVersion = 3)
            val updatedSettings = settingsStore.getCurrentSettings()
            assertEquals("2.0.0", updatedSettings.catalogVersionLabel)
            assertEquals(3, updatedSettings.catalogVersionNumber)
        } finally {
            db.close()
        }
    }
}

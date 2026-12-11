package com.obsidianfit.app.data.local

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

@Database(
    entities = [
        MuscleGroupEntity::class,
        SplitEntity::class,
        ExerciseEntity::class,
        ExercisePreferenceEntity::class,
        WorkoutSessionEntity::class,
        WorkoutSetLogEntity::class,
        ActiveSessionDraftEntity::class,
    ],
    version = 2,
    exportSchema = false,
)
abstract class ObsidianFitDatabase : RoomDatabase() {
    abstract fun catalogDao(): CatalogDao
    abstract fun preferenceDao(): PreferenceDao
    abstract fun workoutLogDao(): WorkoutLogDao
    abstract fun activeSessionDraftDao(): ActiveSessionDraftDao

    companion object {
        @Volatile
        private var INSTANCE: ObsidianFitDatabase? = null

        /**
         * Non-destructive migration from v1 (v1.0.0 / v1.0.1) to v2 (v1.1.0).
         * Preserves 100% of user preferences, completed workout sessions, and set logs.
         */
        val MIGRATION_1_2: Migration = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL("ALTER TABLE exercises ADD COLUMN targetMuscle TEXT NOT NULL DEFAULT ''")
                db.execSQL("ALTER TABLE exercises ADD COLUMN mechanic TEXT NOT NULL DEFAULT ''")
                db.execSQL("ALTER TABLE exercises ADD COLUMN searchAliasesJson TEXT NOT NULL DEFAULT '[]'")
                db.execSQL("ALTER TABLE workout_sessions ADD COLUMN durationMinutes INTEGER NOT NULL DEFAULT 0")
                db.execSQL("ALTER TABLE workout_set_logs ADD COLUMN effortFeel TEXT")
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS `active_session_draft` (
                        `id` INTEGER NOT NULL,
                        `payloadJson` TEXT NOT NULL,
                        `updatedAtMillis` INTEGER NOT NULL,
                        PRIMARY KEY(`id`)
                    )
                    """.trimIndent()
                )
            }
        }

        fun getInstance(context: Context): ObsidianFitDatabase {
            return INSTANCE ?: synchronized(this) {
                INSTANCE ?: Room.databaseBuilder(
                    context.applicationContext,
                    ObsidianFitDatabase::class.java,
                    "obsidian_fit.db"
                )
                    .addMigrations(MIGRATION_1_2)
                    .build()
                    .also { INSTANCE = it }
            }
        }

        fun createInMemory(context: Context): ObsidianFitDatabase {
            return Room.inMemoryDatabaseBuilder(
                context.applicationContext,
                ObsidianFitDatabase::class.java
            )
                .allowMainThreadQueries()
                .addMigrations(MIGRATION_1_2)
                .build()
        }
    }
}

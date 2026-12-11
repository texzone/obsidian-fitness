package com.obsidianfit.app.data.local

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase

@Database(
    entities = [
        MuscleGroupEntity::class,
        SplitEntity::class,
        ExerciseEntity::class,
        ExercisePreferenceEntity::class,
        WorkoutSessionEntity::class,
        WorkoutSetLogEntity::class,
    ],
    version = 1,
    exportSchema = false,
)
abstract class ObsidianFitDatabase : RoomDatabase() {
    abstract fun catalogDao(): CatalogDao
    abstract fun preferenceDao(): PreferenceDao
    abstract fun workoutLogDao(): WorkoutLogDao

    companion object {
        @Volatile
        private var INSTANCE: ObsidianFitDatabase? = null

        fun getInstance(context: Context): ObsidianFitDatabase {
            return INSTANCE ?: synchronized(this) {
                INSTANCE ?: Room.databaseBuilder(
                    context.applicationContext,
                    ObsidianFitDatabase::class.java,
                    "obsidian_fit.db"
                )
                    .fallbackToDestructiveMigration()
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
                .build()
        }
    }
}

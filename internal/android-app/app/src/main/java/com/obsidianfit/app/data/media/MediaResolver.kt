package com.obsidianfit.app.data.media

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.util.LruCache
import java.io.File

sealed interface ExerciseVideoSource {
    data class LocalFile(val file: File) : ExerciseVideoSource
    data class BundledAsset(val assetPath: String) : ExerciseVideoSource

    fun toMediaUri(): Uri = when (this) {
        is LocalFile -> Uri.fromFile(file)
        is BundledAsset -> Uri.parse("asset:///$assetPath")
    }
}

sealed interface ExerciseThumbSource {
    data class LocalFile(val file: File) : ExerciseThumbSource
    data class BundledAsset(val assetPath: String) : ExerciseThumbSource

    val cacheKey: String
        get() = when (this) {
            is LocalFile -> "file:${file.absolutePath}:${file.lastModified()}"
            is BundledAsset -> "asset:$assetPath"
        }
}

class MediaResolver(private val context: Context) {
    val syncedMediaDir: File
        get() = File(context.filesDir, "catalog_media").apply { mkdirs() }

    val stagingMediaDir: File
        get() = File(context.filesDir, "catalog_media_staging").apply { mkdirs() }

    val appUpdatesDir: File
        get() = File(context.filesDir, "app_updates").apply { mkdirs() }

    private val bundledAssetsCache: Set<String> by lazy {
        runCatching {
            context.assets.list("seed_media")?.toSet().orEmpty()
        }.getOrDefault(emptySet())
    }

    fun resolveVideo(exerciseId: String): ExerciseVideoSource? {
        val synced = File(syncedMediaDir, "$exerciseId.mp4")
        if (synced.exists() && synced.length() > 0L) {
            return ExerciseVideoSource.LocalFile(synced)
        }
        val assetName = "$exerciseId.mp4"
        if (assetName in bundledAssetsCache) {
            return ExerciseVideoSource.BundledAsset("seed_media/$assetName")
        }
        return null
    }

    fun resolveThumbnail(exerciseId: String): ExerciseThumbSource? {
        val candidates = listOf(
            "${exerciseId}_thumb.webp",
            "$exerciseId.webp",
            "${exerciseId}_thumb.png",
            "$exerciseId.png",
        )
        for (name in candidates) {
            val file = File(syncedMediaDir, name)
            if (file.exists() && file.length() > 0L) {
                return ExerciseThumbSource.LocalFile(file)
            }
        }
        for (name in candidates) {
            if (name in bundledAssetsCache) {
                return ExerciseThumbSource.BundledAsset("seed_media/$name")
            }
        }
        return null
    }

    /**
     * Deduplicated union of locally available 3D MP4 loops across bundled `assets/seed_media/`
     * and synced `filesDir/catalog_media/`.
     */
    fun countAvailableVideos(exerciseIds: Collection<String> = emptyList()): Int {
        val syncedIds = syncedMediaDir.listFiles()
            ?.asSequence()
            ?.filter { it.isFile && it.name.endsWith(".mp4") && it.length() > 0L }
            ?.map { it.name.removeSuffix(".mp4") }
            ?.toSet()
            .orEmpty()
        val bundledIds = bundledAssetsCache
            .asSequence()
            .filter { it.endsWith(".mp4") }
            .map { it.removeSuffix(".mp4") }
            .toSet()
        val unionIds = syncedIds + bundledIds
        return if (exerciseIds.isEmpty()) unionIds.size else exerciseIds.toSet().count { it in unionIds }
    }

    companion object {
        private val bitmapCache = object : LruCache<String, Bitmap>(24 * 1024 * 1024) {
            override fun sizeOf(key: String, value: Bitmap): Int = value.byteCount
        }

        fun decodeThumbnailBitmap(context: Context, source: ExerciseThumbSource): Bitmap? {
            bitmapCache.get(source.cacheKey)?.let { return it }
            val decoded = runCatching {
                when (source) {
                    is ExerciseThumbSource.LocalFile -> BitmapFactory.decodeFile(source.file.absolutePath)
                    is ExerciseThumbSource.BundledAsset -> context.assets.open(source.assetPath).use { stream ->
                        BitmapFactory.decodeStream(stream)
                    }
                }
            }.getOrNull()
            if (decoded != null) {
                bitmapCache.put(source.cacheKey, decoded)
            }
            return decoded
        }
    }
}

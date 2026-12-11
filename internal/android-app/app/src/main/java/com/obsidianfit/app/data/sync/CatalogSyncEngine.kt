package com.obsidianfit.app.data.sync

import android.content.Context
import com.obsidianfit.app.data.local.CatalogDao
import com.obsidianfit.app.data.local.CatalogMappers.toEntity
import com.obsidianfit.app.data.local.SettingsDataStore
import com.obsidianfit.app.data.media.MediaResolver
import com.obsidianfit.app.data.model.ExerciseDto
import com.obsidianfit.app.data.model.RemoteAppUpdateDto
import com.obsidianfit.app.data.model.RemoteManifestDto
import com.obsidianfit.app.data.model.SeedCatalogDto
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import java.io.InputStream
import java.net.URI
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import java.util.zip.ZipInputStream

sealed interface SyncOutcome {
    data class UpToDate(val versionLabel: String) : SyncOutcome
    data class Updated(
        val versionLabel: String,
        val addedCount: Int,
        val updatedCount: Int,
        val downloadedMediaCount: Int,
        val releaseNotes: String,
        val appUpdate: RemoteAppUpdateDto?,
    ) : SyncOutcome
    data class Error(val message: String) : SyncOutcome
}

class CatalogSyncEngine(
    private val context: Context,
    private val catalogDao: CatalogDao,
    private val settingsStore: SettingsDataStore,
    private val mediaResolver: MediaResolver,
    private val httpClient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(30, TimeUnit.SECONDS)
        .build(),
    private val json: Json = Json { ignoreUnknownKeys = true },
) {
    suspend fun ensureSeedLoaded() = withContext(Dispatchers.IO) {
        val activeCount = catalogDao.countActiveExercises()
        val enrichedCount = catalogDao.countEnrichedExercises()
        val appliedSeedVersion = settingsStore.getBundledSeedAppliedVersion()
        if (activeCount > 0 && enrichedCount >= activeCount && appliedSeedVersion >= BUNDLED_CATALOG_VERSION_NUMBER) {
            return@withContext
        }
        val raw = context.assets.open("seed_catalog/workout-catalog.json")
            .bufferedReader()
            .use { it.readText() }
        val seed = json.decodeFromString<SeedCatalogDto>(raw)
        if (activeCount == 0) {
            catalogDao.replaceCatalogContent(
                muscleGroups = seed.muscleGroups.mapIndexed { index, dto -> dto.toEntity(index) },
                splits = seed.splits.map { it.toEntity() },
                exercises = seed.exercises.map { it.toEntity() },
            )
        } else {
            // Non-destructive upgrade from v1.0.x / v1.1.0: enrich any v1.0 rows missing metadata
            // and upsert all newly bundled v2.0.0 exercises without touching user logs,
            // preferences, or extra user-synced exercises.
            val existingById = catalogDao.getAllExercises().associateBy { it.id }
            val merged = seed.exercises.map { dto ->
                val existing = existingById[dto.id]
                if (existing != null) {
                    existing.copy(
                        targetMuscle = existing.targetMuscle.ifBlank { dto.targetMuscle.orEmpty() },
                        mechanic = existing.mechanic.ifBlank { dto.mechanic.orEmpty() },
                        searchAliasesJson = if (existing.searchAliasesJson == "[]" || existing.searchAliasesJson.isBlank()) {
                            com.obsidianfit.app.data.local.CatalogMappers.encodeStringList(dto.searchAliases)
                        } else {
                            existing.searchAliasesJson
                        },
                    )
                } else {
                    dto.toEntity()
                }
            }
            if (catalogDao.getMuscleGroups().isEmpty()) {
                catalogDao.upsertMuscleGroups(seed.muscleGroups.mapIndexed { index, dto -> dto.toEntity(index) })
            }
            if (catalogDao.getSplits().isEmpty()) {
                catalogDao.upsertSplits(seed.splits.map { it.toEntity() })
            }
            catalogDao.upsertExercises(merged)
        }
        settingsStore.markBundledSeedApplied(
            seedVersionNumber = BUNDLED_CATALOG_VERSION_NUMBER,
            versionLabel = seed.version.ifBlank { BUNDLED_CATALOG_VERSION_LABEL },
            exerciseCount = seed.exercises.size,
        )
    }

    suspend fun syncFromRemote(
        manifestUrl: String,
        accessToken: String = "",
    ): SyncOutcome = withContext(Dispatchers.IO) {
        val resolvedUrl = resolveSyncInput(manifestUrl, accessToken)
        if (resolvedUrl.isBlank()) {
            return@withContext SyncOutcome.Error("Enter a GitHub repo (owner/repo) or manifest URL first, or use Import ZIP.")
        }
        val currentSettings = settingsStore.getCurrentSettings()
        val requestBuilder = Request.Builder().url(resolvedUrl)
        if (currentSettings.catalogEtag.isNotBlank()) {
            requestBuilder.header("If-None-Match", currentSettings.catalogEtag)
        }
        if (accessToken.isNotBlank()) {
            requestBuilder.header("Authorization", "Bearer ${accessToken.trim()}")
        }

        val response = runCatching { httpClient.newCall(requestBuilder.build()).execute() }
            .getOrElse { err ->
                return@withContext SyncOutcome.Error("Network error: ${err.message ?: "unable to reach sync host"}")
            }

        response.use { res ->
            if (res.code == 304) {
                return@withContext SyncOutcome.UpToDate(currentSettings.catalogVersionLabel)
            }
            if (!res.isSuccessful) {
                return@withContext SyncOutcome.Error("Sync failed (HTTP ${res.code})")
            }
            val body = res.body?.string().orEmpty()
            if (body.isBlank()) {
                return@withContext SyncOutcome.Error("Empty manifest received from sync host")
            }
            val newEtag = res.header("ETag").orEmpty()
            val manifest = parseManifestFlexible(body)
                ?: return@withContext SyncOutcome.Error("Invalid catalog manifest JSON format")

            val hydrated = try {
                hydrateCatalogFromPath(manifest) { catalogPath, expectedSha ->
                    downloadAndVerifyText(resolvedUrl, catalogPath, accessToken.trim(), expectedSha)
                }
            } catch (e: Exception) {
                return@withContext SyncOutcome.Error("Catalog verification failed: ${e.message ?: "unknown error"}")
            }

            try {
                applyManifest(
                    manifest = hydrated,
                    etag = newEtag,
                    mediaFetcher = { relativePath, expectedSha ->
                        downloadAndVerifyMedia(resolvedUrl, relativePath, accessToken.trim(), expectedSha)
                    }
                )
            } catch (e: Exception) {
                SyncOutcome.Error("Sync verification failed: ${e.message ?: "unknown error"}")
            }
        }
    }

    suspend fun importZipStream(inputStream: InputStream): SyncOutcome = withContext(Dispatchers.IO) {
        val stagingRoot = File(mediaResolver.stagingMediaDir, "zip_${System.currentTimeMillis()}").apply { mkdirs() }
        try {
            var manifestJson: String? = null
            val jsonFilesByName = mutableMapOf<String, ByteArray>()
            val extractedMedia = mutableMapOf<String, File>()

            ZipInputStream(inputStream).use { zis ->
                var entry = zis.nextEntry
                while (entry != null) {
                    val safeName = entry.name.replace('\\', '/').trimStart('/')
                    if (!entry.isDirectory && !safeName.contains("..")) {
                        val baseName = safeName.substringAfterLast('/')
                        if (baseName.endsWith(".json", ignoreCase = true)) {
                            val bytes = zis.readBytes()
                            jsonFilesByName[baseName] = bytes
                            jsonFilesByName[safeName] = bytes
                            if (baseName == "manifest.json" || (baseName == "workout-catalog.json" && manifestJson == null)) {
                                manifestJson = bytes.decodeToString()
                            }
                        } else if (baseName.endsWith(".mp4") || baseName.endsWith(".webp") || baseName.endsWith(".png")) {
                            val outFile = File(stagingRoot, baseName)
                            outFile.outputStream().use { zis.copyTo(it) }
                            extractedMedia[baseName] = outFile
                        }
                    }
                    zis.closeEntry()
                    entry = zis.nextEntry
                }
            }

            val rawManifest = manifestJson
                ?: return@withContext SyncOutcome.Error("ZIP bundle does not contain manifest.json or workout-catalog.json")
            val parsedManifest = parseManifestFlexible(rawManifest)
                ?: return@withContext SyncOutcome.Error("Invalid manifest JSON inside ZIP bundle")

            val hydrated = hydrateCatalogFromPath(parsedManifest) { catalogPath, expectedSha ->
                val cleanKey = catalogPath.trimStart('/')
                val bytes = jsonFilesByName[cleanKey] ?: jsonFilesByName[cleanKey.substringAfterLast('/')]
                    ?: error("ZIP bundle missing referenced $catalogPath")
                if (!expectedSha.isNullOrBlank()) {
                    val actual = sha256HexBytes(bytes)
                    if (!actual.equals(expectedSha, ignoreCase = true)) {
                        error("SHA-256 mismatch for $catalogPath")
                    }
                }
                bytes.decodeToString()
            }

            applyManifest(
                manifest = hydrated,
                etag = "",
                mediaFetcher = { relativePath, expectedSha ->
                    val fileName = relativePath.substringAfterLast('/')
                    val staged = extractedMedia[fileName] ?: return@applyManifest null
                    if (!expectedSha.isNullOrBlank()) {
                        val actual = sha256Hex(staged)
                        if (!actual.equals(expectedSha, ignoreCase = true)) {
                            error("SHA-256 mismatch for $fileName")
                        }
                    }
                    staged
                }
            )
        } catch (e: Exception) {
            SyncOutcome.Error("ZIP import failed: ${e.message ?: "unknown error"}")
        } finally {
            stagingRoot.deleteRecursively()
        }
    }

    suspend fun downloadAndVerifyApk(
        appUpdate: RemoteAppUpdateDto,
        manifestUrl: String,
        accessToken: String = "",
    ): Result<File> = withContext(Dispatchers.IO) {
        runCatching {
            val resolvedUrl = resolveRelativeUrl(manifestUrl, appUpdate.apkUrl)
            val reqBuilder = Request.Builder().url(resolvedUrl)
            if (accessToken.isNotBlank()) {
                reqBuilder.header("Authorization", "Bearer ${accessToken.trim()}")
            }
            val destFile = File(mediaResolver.appUpdatesDir, "obsidian-fit-${appUpdate.latestVersionName}.apk")
            val tempFile = File(mediaResolver.appUpdatesDir, "download_${System.currentTimeMillis()}.tmp")
            httpClient.newCall(reqBuilder.build()).execute().use { res ->
                if (!res.isSuccessful) error("APK download failed (HTTP ${res.code})")
                val stream = res.body?.byteStream() ?: error("Empty APK response")
                tempFile.outputStream().use { out -> stream.copyTo(out) }
            }
            if (appUpdate.apkSha256.isNotBlank()) {
                val actual = sha256Hex(tempFile)
                if (!actual.equals(appUpdate.apkSha256, ignoreCase = true)) {
                    tempFile.delete()
                    error("APK SHA-256 verification failed")
                }
            }
            if (destFile.exists()) destFile.delete()
            if (!tempFile.renameTo(destFile)) {
                tempFile.copyTo(destFile, overwrite = true)
                tempFile.delete()
            }
            destFile
        }
    }

    private suspend fun hydrateCatalogFromPath(
        manifest: RemoteManifestDto,
        fetchCatalogText: suspend (catalogPath: String, expectedSha256: String?) -> String,
    ): RemoteManifestDto {
        val catalogPath = manifest.catalogPath
        val baseCatalog = if (!catalogPath.isNullOrBlank() && manifest.exercises.isEmpty()) {
            val rawCatalog = fetchCatalogText(catalogPath, manifest.catalogSha256)
            json.decodeFromString<SeedCatalogDto>(rawCatalog)
        } else {
            null
        }

        val mediaById = manifest.media.associateBy { it.id }
        val mergedExercises: List<ExerciseDto> = (baseCatalog?.exercises ?: manifest.exercises).map { ex ->
            val media = mediaById[ex.id]
            if (media != null) {
                ex.copy(
                    videoPath = ex.videoPath ?: media.videoPath.ifBlank { null },
                    videoSha256 = ex.videoSha256 ?: media.videoSha256.ifBlank { null },
                    thumbPath = ex.thumbPath ?: media.thumbPath.ifBlank { null },
                    thumbSha256 = ex.thumbSha256 ?: media.thumbSha256.ifBlank { null },
                )
            } else {
                ex
            }
        }

        return manifest.copy(
            version = manifest.version?.takeIf { it.isNotBlank() } ?: baseCatalog?.version,
            muscleGroups = manifest.muscleGroups.ifEmpty { baseCatalog?.muscleGroups.orEmpty() },
            splits = manifest.splits.ifEmpty { baseCatalog?.splits.orEmpty() },
            exercises = mergedExercises,
        )
    }

    internal suspend fun applyManifest(
        manifest: RemoteManifestDto,
        etag: String,
        mediaFetcher: suspend (relativePath: String, expectedSha256: String?) -> File?,
    ): SyncOutcome {
        val existingById = catalogDao.getAllExercises().associateBy { it.id }
        var addedCount = 0
        var updatedCount = 0
        var downloadedMedia = 0

        for (dto in manifest.exercises) {
            val existing = existingById[dto.id]
            val isNew = existing == null
            val isChanged = existing != null && (
                dto.revision > existing.revision ||
                    (!dto.videoSha256.isNullOrBlank() && dto.videoSha256 != existing.mediaSha256) ||
                    dto.name != existing.name ||
                    dto.shortBlurb != existing.shortBlurb ||
                    dto.deprecated != existing.deprecated
                )
            if (isNew) addedCount++ else if (isChanged) updatedCount++

            val videoPath = dto.videoPath
            val targetVideo = File(mediaResolver.syncedMediaDir, "${dto.id}.mp4")
            val videoAlreadyMatches = targetVideo.exists() && targetVideo.length() > 0L && (
                dto.videoSha256.isNullOrBlank() || sha256Hex(targetVideo).equals(dto.videoSha256, ignoreCase = true)
                )
            if (!videoPath.isNullOrBlank() && !videoAlreadyMatches) {
                val stagedVideo = mediaFetcher(videoPath, dto.videoSha256)
                if (stagedVideo != null && stagedVideo.exists()) {
                    atomicPromote(stagedVideo, targetVideo)
                    downloadedMedia++
                }
            }

            val thumbPath = dto.thumbPath
            if (!thumbPath.isNullOrBlank()) {
                val ext = thumbPath.substringAfterLast('.', "webp")
                val targetThumb = File(mediaResolver.syncedMediaDir, "${dto.id}_thumb.$ext")
                val thumbAlreadyMatches = targetThumb.exists() && targetThumb.length() > 0L && (
                    dto.thumbSha256.isNullOrBlank() || sha256Hex(targetThumb).equals(dto.thumbSha256, ignoreCase = true)
                    )
                if (!thumbAlreadyMatches) {
                    val stagedThumb = mediaFetcher(thumbPath, dto.thumbSha256)
                    if (stagedThumb != null && stagedThumb.exists()) {
                        atomicPromote(stagedThumb, targetThumb)
                    }
                }
            }
        }

        // Atomic Room upsert — NEVER touches exercise_preferences or workout_set_logs!
        catalogDao.replaceCatalogContent(
            muscleGroups = manifest.muscleGroups.mapIndexed { idx, dto -> dto.toEntity(idx) },
            splits = manifest.splits.map { it.toEntity() },
            exercises = manifest.exercises.map { it.toEntity() },
        )

        val versionLabel = manifest.version?.takeIf { it.isNotBlank() } ?: "1.${manifest.catalogVersion}.0"
        val notes = manifest.releaseNotes.ifBlank {
            when {
                addedCount > 0 && updatedCount > 0 -> "+$addedCount new, $updatedCount updated"
                addedCount > 0 -> "+$addedCount new workout${if (addedCount > 1) "s" else ""} added"
                updatedCount > 0 -> "$updatedCount workout${if (updatedCount > 1) "s" else ""} updated"
                else -> "Catalog v$versionLabel verified"
            }
        }

        settingsStore.recordSyncResult(
            versionLabel = versionLabel,
            versionNumber = manifest.catalogVersion,
            etag = etag,
            syncedAtMillis = System.currentTimeMillis(),
            notes = notes,
            appUpdate = manifest.appUpdate,
        )

        return SyncOutcome.Updated(
            versionLabel = versionLabel,
            addedCount = addedCount,
            updatedCount = updatedCount,
            downloadedMediaCount = downloadedMedia,
            releaseNotes = notes,
            appUpdate = manifest.appUpdate,
        )
    }

    private fun parseManifestFlexible(raw: String): RemoteManifestDto? {
        return runCatching {
            json.decodeFromString<RemoteManifestDto>(raw)
        }.getOrNull()?.takeIf {
            !it.catalogPath.isNullOrBlank() || it.exercises.isNotEmpty() || it.muscleGroups.isNotEmpty()
        } ?: runCatching {
            val seed = json.decodeFromString<SeedCatalogDto>(raw)
            RemoteManifestDto(
                version = seed.version,
                catalogVersion = 1,
                publishedAt = seed.generatedAt,
                muscleGroups = seed.muscleGroups,
                splits = seed.splits,
                exercises = seed.exercises,
            )
        }.getOrNull()
    }

    private fun downloadAndVerifyText(
        manifestUrl: String,
        relativePath: String,
        accessToken: String,
        expectedSha256: String?,
    ): String {
        val url = resolveRelativeUrl(manifestUrl, relativePath)
        val reqBuilder = Request.Builder().url(url)
        if (accessToken.isNotBlank()) {
            reqBuilder.header("Authorization", "Bearer $accessToken")
        }
        val bytes = httpClient.newCall(reqBuilder.build()).execute().use { res ->
            if (!res.isSuccessful) error("HTTP ${res.code} fetching $relativePath")
            res.body?.bytes() ?: error("Empty response for $relativePath")
        }
        if (!expectedSha256.isNullOrBlank()) {
            val actual = sha256HexBytes(bytes)
            if (!actual.equals(expectedSha256, ignoreCase = true)) {
                error("SHA-256 mismatch for $relativePath")
            }
        }
        return bytes.decodeToString()
    }

    private fun downloadAndVerifyMedia(
        manifestUrl: String,
        relativePath: String,
        accessToken: String,
        expectedSha256: String?,
    ): File {
        val url = resolveRelativeUrl(manifestUrl, relativePath)
        val reqBuilder = Request.Builder().url(url)
        if (accessToken.isNotBlank()) {
            reqBuilder.header("Authorization", "Bearer $accessToken")
        }
        val tempFile = File(mediaResolver.stagingMediaDir, "dl_${System.nanoTime()}.tmp")
        httpClient.newCall(reqBuilder.build()).execute().use { res ->
            if (!res.isSuccessful) error("Media HTTP ${res.code} for $relativePath")
            val body = res.body?.byteStream() ?: error("Empty media body")
            tempFile.outputStream().use { body.copyTo(it) }
        }
        if (!expectedSha256.isNullOrBlank()) {
            val actual = sha256Hex(tempFile)
            if (!actual.equals(expectedSha256, ignoreCase = true)) {
                tempFile.delete()
                error("SHA-256 mismatch for $relativePath")
            }
        }
        return tempFile
    }

    private fun atomicPromote(source: File, destination: File) {
        destination.parentFile?.mkdirs()
        if (destination.exists()) destination.delete()
        if (!source.renameTo(destination)) {
            source.copyTo(destination, overwrite = true)
            source.delete()
        }
    }

    companion object {
        const val BUNDLED_CATALOG_VERSION_LABEL = "2.0.0"
        const val BUNDLED_CATALOG_VERSION_NUMBER = 3

        private val OWNER_REPO_REGEX = Regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
        private val GITHUB_URL_REGEX = Regex("^https?://(?:www\\.)?github\\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\\.git)?/?$")

        /**
         * Resolves GitHub shorthand or explicit URLs to the concrete manifest.json URL:
         * - `owner/repo` -> `https://raw.githubusercontent.com/<owner>/<repo>/main/manifest.json`
         * - `https://github.com/owner/repo` -> `https://raw.githubusercontent.com/<owner>/<repo>/main/manifest.json`
         * - Full `https://...` URLs (including `*.github.io` GitHub Pages) -> accepted verbatim
         *   (appending `manifest.json` only if it does not already end in `.json`).
         */
        fun resolveSyncInput(rawInput: String, accessToken: String = ""): String {
            val trimmed = rawInput.trim()
            if (trimmed.isBlank()) return ""

            if (OWNER_REPO_REGEX.matches(trimmed)) {
                val (owner, repo) = trimmed.split("/")
                return "https://raw.githubusercontent.com/$owner/$repo/main/manifest.json"
            }

            val ghMatch = GITHUB_URL_REGEX.matchEntire(trimmed)
            if (ghMatch != null) {
                val owner = ghMatch.groupValues[1]
                val repo = ghMatch.groupValues[2]
                return "https://raw.githubusercontent.com/$owner/$repo/main/manifest.json"
            }

            if (trimmed.startsWith("http://") || trimmed.startsWith("https://")) {
                return if (trimmed.endsWith(".json", ignoreCase = true)) {
                    trimmed
                } else {
                    "${trimmed.trimEnd('/')}/manifest.json"
                }
            }

            return "https://${trimmed.trimEnd('/')}/manifest.json"
        }

        fun resolveRelativeUrl(baseUrl: String, path: String): String {
            if (path.startsWith("http://") || path.startsWith("https://")) return path
            return URI.create(baseUrl).resolve(path).toString()
        }

        fun sha256HexBytes(bytes: ByteArray): String {
            val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
            return digest.joinToString("") { "%02x".format(it) }
        }

        fun sha256Hex(file: File): String {
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { input ->
                val buf = ByteArray(8192)
                var read = input.read(buf)
                while (read != -1) {
                    digest.update(buf, 0, read)
                    read = input.read(buf)
                }
            }
            return digest.digest().joinToString("") { "%02x".format(it) }
        }
    }
}

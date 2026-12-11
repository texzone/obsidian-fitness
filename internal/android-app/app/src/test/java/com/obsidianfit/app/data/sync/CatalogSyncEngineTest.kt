package com.obsidianfit.app.data.sync

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import com.obsidianfit.app.data.local.ExercisePreferenceEntity
import com.obsidianfit.app.data.local.ObsidianFitDatabase
import com.obsidianfit.app.data.local.SettingsDataStore
import com.obsidianfit.app.data.local.WorkoutSessionEntity
import com.obsidianfit.app.data.local.WorkoutSetLogEntity
import com.obsidianfit.app.data.media.MediaResolver
import com.obsidianfit.app.data.model.ExercisePreference
import com.obsidianfit.app.data.model.RemoteAppUpdateDto
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okio.Buffer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.security.MessageDigest
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class CatalogSyncEngineTest {

    private lateinit var context: Context
    private lateinit var db: ObsidianFitDatabase
    private lateinit var settingsStore: SettingsDataStore
    private lateinit var mediaResolver: MediaResolver
    private lateinit var syncEngine: CatalogSyncEngine
    private lateinit var server: MockWebServer

    @Before
    fun setup() {
        context = ApplicationProvider.getApplicationContext()
        db = ObsidianFitDatabase.createInMemory(context)
        settingsStore = SettingsDataStore(context)
        mediaResolver = MediaResolver(context)
        mediaResolver.syncedMediaDir.listFiles()?.forEach { it.delete() }
        mediaResolver.appUpdatesDir.listFiles()?.forEach { it.delete() }
        syncEngine = CatalogSyncEngine(context, db.catalogDao(), settingsStore, mediaResolver)
        server = MockWebServer()
        server.start()
    }

    @After
    fun teardown() {
        db.close()
        server.shutdown()
    }

    @Test
    fun apkUpdateIsSavedWhenTheCatalogVersionIsUnchangedAndSurvivesHttp304() = runBlocking {
        syncEngine.ensureSeedLoaded()
        val catalogVersion = settingsStore.getCurrentSettings().catalogVersionNumber
        val body = """
            {
              "version": "2.0.0",
              "catalogVersion": $catalogVersion,
              "exercises": [{"id": "machine-chest-press", "name": "Chest Press", "muscleGroup": "chest"}],
              "appUpdate": {
                "latestVersionCode": 1000,
                "latestVersionName": "9.9.9",
                "apkUrl": "https://github.com/texzone/obsidian-fitness/releases/download/v9.9.9/app.apk",
                "apkSha256": "${"a".repeat(64)}",
                "notes": "New app version"
              }
            }
        """.trimIndent()
        server.enqueue(MockResponse().setBody(body).setHeader("ETag", "app-update-etag"))
        assertTrue(syncEngine.syncFromRemote(server.url("/manifest.json").toString()) is SyncOutcome.Updated)
        val settings = settingsStore.getCurrentSettings()
        assertEquals(catalogVersion, settings.catalogVersionNumber)
        val update = requireNotNull(settings.availableAppUpdate)
        assertEquals(1000, update.latestVersionCode)
        assertEquals("9.9.9", update.latestVersionName)
        assertEquals("a".repeat(64), update.apkSha256)
        assertEquals("New app version", update.notes)

        server.enqueue(MockResponse().setResponseCode(304))
        assertTrue(syncEngine.syncFromRemote(server.url("/manifest.json").toString()) is SyncOutcome.UpToDate)
        assertEquals(update, settingsStore.getCurrentSettings().availableAppUpdate)
    }

    @Test
    fun apkDownloadVerifiesTheChecksumAndStoresTheInstallFile() = runBlocking {
        val bytes = "test APK download".toByteArray()
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        val update = RemoteAppUpdateDto(1000, "9.9.9", server.url("/release/app.apk").toString(), digest)
        server.enqueue(MockResponse().setBody(Buffer().write(bytes)))

        val file = syncEngine.downloadAndVerifyApk(update, server.url("/manifest.json").toString()).getOrThrow()
        assertEquals(File(mediaResolver.appUpdatesDir, "obsidian-fit-9.9.9.apk"), file)
        assertTrue(file.readBytes().contentEquals(bytes))
        val request = server.takeRequest()
        assertEquals("/release/app.apk", request.path)
        assertEquals(null, request.getHeader("Authorization"))
    }

    @Test
    fun apkDownloadRejectsAnIncorrectChecksumWithoutPublishingAnInstallFile() = runBlocking {
        val update = RemoteAppUpdateDto(1000, "9.9.9", server.url("/release/app.apk").toString(), "0".repeat(64))
        server.enqueue(MockResponse().setBody("damaged APK"))

        val result = syncEngine.downloadAndVerifyApk(update, server.url("/manifest.json").toString())
        assertTrue(result.isFailure)
        assertTrue(result.exceptionOrNull()?.message.orEmpty().contains("APK SHA-256 verification failed"))
        assertTrue(mediaResolver.appUpdatesDir.listFiles().isNullOrEmpty())
    }

    @Test
    fun githubShorthandUrlResolutionHandlesRawAndFullUrls() {
        assertEquals(
            "https://raw.githubusercontent.com/texzone/obsidian-fitness/main/manifest.json",
            CatalogSyncEngine.resolveSyncInput("texzone/obsidian-fitness", ""),
        )
        assertEquals(
            "https://raw.githubusercontent.com/texzone/obsidian-fitness/main/manifest.json",
            CatalogSyncEngine.resolveSyncInput("texzone/obsidian-fitness", "github_pat_abc123"),
        )
        assertEquals(
            "https://raw.githubusercontent.com/texzone/obsidian-fitness/main/manifest.json",
            CatalogSyncEngine.resolveSyncInput("https://github.com/texzone/obsidian-fitness", ""),
        )
        assertEquals(
            "https://raw.githubusercontent.com/texzone/obsidian-fitness/main/manifest.json",
            CatalogSyncEngine.resolveSyncInput("https://raw.githubusercontent.com/texzone/obsidian-fitness/main/", ""),
        )
        assertEquals(
            "https://texzone.github.io/obsidian-fitness/manifest.json",
            CatalogSyncEngine.resolveSyncInput("https://texzone.github.io/obsidian-fitness/", ""),
        )
        assertEquals(
            "https://example.com/custom/manifest.json",
            CatalogSyncEngine.resolveSyncInput("https://example.com/custom/manifest.json", ""),
        )
    }

    @Test
    fun bundledSeedAssetsReportAll200VideosAndEnrichedV200MetadataOnFreshInstall() = runBlocking {
        syncEngine.ensureSeedLoaded()
        val entities = db.catalogDao().getAllExercises()
        val ids = entities.map { it.id }
        assertEquals(200, ids.size)
        assertEquals(200, mediaResolver.countAvailableVideos(ids))
        for (entity in entities) {
            assertNotNull("Expected bundled MP4 for ${entity.id}", mediaResolver.resolveVideo(entity.id))
            assertNotNull("Expected bundled WebP thumb for ${entity.id}", mediaResolver.resolveThumbnail(entity.id))
            assertTrue("Expected targetMuscle on ${entity.id}", !entity.targetMuscle.isNullOrBlank())
            assertTrue("Expected mechanic on ${entity.id}", entity.mechanic == "compound" || entity.mechanic == "isolation")
            assertTrue("Expected searchAliasesJson on ${entity.id}", entity.searchAliasesJson.length > 5)
        }
    }

    @Test
    fun deltaSyncAddsNewExerciseDownloadsVerifiedMediaAndPreservesUserPreferencesAndLogs() = runBlocking {
        syncEngine.ensureSeedLoaded()
        assertEquals(200, db.catalogDao().countActiveExercises())

        db.preferenceDao().upsertPreference(
            ExercisePreferenceEntity("machine-chest-press", ExercisePreference.REQUIRED.name, 1000L)
        )
        db.preferenceDao().upsertPreference(
            ExercisePreferenceEntity("pec-deck-chest-fly", ExercisePreference.BANNED.name, 1000L)
        )
        db.workoutLogDao().saveCompletedSession(
            WorkoutSessionEntity("s1", "Chest & Triceps", "chest", "triceps", 3, 2, 1000L, 2000L, "COMPLETED"),
            listOf(WorkoutSetLogEntity(0L, "s1", "machine-chest-press", "chest", 0, 1, 135.0, 10, 2000L)),
        )

        val fakeMp4Bytes = "FAKE_MP4_3D_ANIMATION_LOOP_DATA".toByteArray()
        val mp4Sha256 = MessageDigest.getInstance("SHA-256")
            .digest(fakeMp4Bytes)
            .joinToString("") { "%02x".format(it) }

        val manifestJson = """
            {
              "schemaVersion": 1,
              "version": "1.1.0",
              "catalogVersion": 2,
              "releaseNotes": "Added Bayesian Cable Curl",
              "exercises": [
                {
                  "id": "machine-chest-press",
                  "revision": 2,
                  "name": "Seated Chest Press Machine",
                  "muscleGroup": "chest",
                  "equipment": "machine",
                  "difficulty": "beginner",
                  "defaultSets": 3,
                  "repRange": "10-12",
                  "restSeconds": 60,
                  "shortBlurb": "Updated blurb from live sync!"
                },
                {
                  "id": "new-chat-workout",
                  "revision": 1,
                  "name": "Bayesian Cable Curl",
                  "muscleGroup": "biceps",
                  "equipment": "cable",
                  "difficulty": "beginner",
                  "defaultSets": 3,
                  "repRange": "10-12",
                  "restSeconds": 60,
                  "shortBlurb": "Added directly from chat!",
                  "videoPath": "media/new-chat-workout.mp4",
                  "videoSha256": "$mp4Sha256"
                }
              ]
            }
        """.trimIndent()

        server.enqueue(MockResponse().setResponseCode(200).addHeader("ETag", "\"v2-etag\"").setBody(manifestJson))
        server.enqueue(MockResponse().setResponseCode(200).setBody(Buffer().write(fakeMp4Bytes)))

        val outcome = syncEngine.syncFromRemote(server.url("/manifest.json").toString(), "test_pat_123")
        assertTrue(outcome is SyncOutcome.Updated)
        val updated = outcome as SyncOutcome.Updated
        assertEquals("1.1.0", updated.versionLabel)
        assertEquals(1, updated.addedCount)
        assertEquals(1, updated.updatedCount)
        assertEquals(1, updated.downloadedMediaCount)

        val req1 = server.takeRequest()
        assertEquals("Bearer test_pat_123", req1.getHeader("Authorization"))

        assertEquals(201, db.catalogDao().countActiveExercises())
        assertNotNull(mediaResolver.resolveVideo("new-chat-workout"))
        assertTrue(File(mediaResolver.syncedMediaDir, "new-chat-workout.mp4").exists())

        val prefs = db.preferenceDao().getAllPreferences().associate { it.exerciseId to it.preference }
        assertEquals(ExercisePreference.REQUIRED.name, prefs["machine-chest-press"])
        assertEquals(ExercisePreference.BANNED.name, prefs["pec-deck-chest-fly"])
        val loggedSets = db.workoutLogDao().getSetsForSession("s1")
        assertEquals(1, loggedSets.size)
        assertEquals(135.0, loggedSets.first().weight, 0.01)

        server.enqueue(MockResponse().setResponseCode(304))
        val secondOutcome = syncEngine.syncFromRemote(server.url("/manifest.json").toString(), "test_pat_123")
        assertTrue(secondOutcome is SyncOutcome.UpToDate)
    }

    @Test
    fun realGeneratedSyncRepoPayloadEndToEndSync() = runBlocking {
        val payloadRoot = File(requireNotNull(System.getProperty("obsidian.repoRoot")))
        assertTrue("Expected repository manifest at ${payloadRoot.absolutePath}", File(payloadRoot, "manifest.json").isFile)

        // Pre-populate preferences & workout logs before remote sync
        db.preferenceDao().upsertPreference(
            ExercisePreferenceEntity("wide-grip-lat-pulldown", ExercisePreference.FAVORITE.name, 1000L)
        )
        db.preferenceDao().upsertPreference(
            ExercisePreferenceEntity("machine-chest-press", ExercisePreference.REQUIRED.name, 1000L)
        )
        db.workoutLogDao().saveCompletedSession(
            WorkoutSessionEntity("s-e2e", "Back & Biceps", "back", "biceps", 3, 2, 1000L, 2000L, "COMPLETED"),
            listOf(WorkoutSetLogEntity(0L, "s-e2e", "wide-grip-lat-pulldown", "back", 0, 1, 120.0, 10, 2000L)),
        )

        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val rel = request.path?.trimStart('/') ?: return MockResponse().setResponseCode(404)
                val target = File(payloadRoot, rel)
                if (!target.exists() || !target.isFile) {
                    return MockResponse().setResponseCode(404)
                }
                return MockResponse()
                    .setResponseCode(200)
                    .addHeader("ETag", "\"v1.0.0-payload\"")
                    .setBody(Buffer().write(target.readBytes()))
            }
        }

        val outcome = syncEngine.syncFromRemote(server.url("/").toString())
        assertTrue("Expected SyncOutcome.Updated, got $outcome", outcome is SyncOutcome.Updated)
        val updated = outcome as SyncOutcome.Updated
        assertEquals("2.0.0", updated.versionLabel)
        assertEquals(200, updated.addedCount)
        assertEquals(200, updated.downloadedMediaCount)
        assertEquals(200, db.catalogDao().countActiveExercises())

        // Verify enriched v2.0.0 fields synced cleanly into Room
        val syncedEntities = db.catalogDao().getAllExercises()
        assertTrue(syncedEntities.all { !it.targetMuscle.isNullOrBlank() && (it.mechanic == "compound" || it.mechanic == "isolation") })

        // Verify all 200 MP4 + 200 WebP files exist in syncedMediaDir
        val syncedMp4s = mediaResolver.syncedMediaDir.listFiles()?.count { it.name.endsWith(".mp4") } ?: 0
        val syncedWebps = mediaResolver.syncedMediaDir.listFiles()?.count { it.name.endsWith("_thumb.webp") } ?: 0
        assertEquals(200, syncedMp4s)
        assertEquals(200, syncedWebps)
        assertEquals(200, mediaResolver.countAvailableVideos(syncedEntities.map { it.id }))

        // Verify user preferences & workout logs untouched
        val prefs = db.preferenceDao().getAllPreferences().associate { it.exerciseId to it.preference }
        assertEquals(ExercisePreference.FAVORITE.name, prefs["wide-grip-lat-pulldown"])
        assertEquals(ExercisePreference.REQUIRED.name, prefs["machine-chest-press"])
        assertEquals(1, db.workoutLogDao().getSetsForSession("s-e2e").size)
    }

    @Test
    fun realGeneratedCatalogZipEndToEndImport() = runBlocking {
        val payloadRoot = File(requireNotNull(System.getProperty("obsidian.repoRoot")))
        val zipBytes = ByteArrayOutputStream().use { output ->
            ZipOutputStream(output).use { zip ->
                val files = listOf(File(payloadRoot, "manifest.json"), File(payloadRoot, "catalog.json")) +
                    File(payloadRoot, "media").walkTopDown().filter { it.isFile }.toList()
                for (file in files) {
                    zip.putNextEntry(ZipEntry(file.relativeTo(payloadRoot).invariantSeparatorsPath))
                    file.inputStream().use { it.copyTo(zip) }
                    zip.closeEntry()
                }
            }
            output.toByteArray()
        }

        db.preferenceDao().upsertPreference(
            ExercisePreferenceEntity("cable-rope-triceps-pushdown", ExercisePreference.BANNED.name, 1000L)
        )

        val outcome = ByteArrayInputStream(zipBytes).use { syncEngine.importZipStream(it) }
        assertTrue("Expected SyncOutcome.Updated from ZIP, got $outcome", outcome is SyncOutcome.Updated)
        val updated = outcome as SyncOutcome.Updated
        assertEquals("2.0.0", updated.versionLabel)
        assertEquals(200, updated.downloadedMediaCount)
        assertEquals(200, db.catalogDao().countActiveExercises())
        assertTrue(db.catalogDao().getAllExercises().all { !it.targetMuscle.isNullOrBlank() })

        val syncedMp4s = mediaResolver.syncedMediaDir.listFiles()?.count { it.name.endsWith(".mp4") } ?: 0
        val syncedWebps = mediaResolver.syncedMediaDir.listFiles()?.count { it.name.endsWith("_thumb.webp") } ?: 0
        assertEquals(200, syncedMp4s)
        assertEquals(200, syncedWebps)

        val prefs = db.preferenceDao().getAllPreferences().associate { it.exerciseId to it.preference }
        assertEquals(ExercisePreference.BANNED.name, prefs["cable-rope-triceps-pushdown"])
    }

    @Test
    fun offlineZipImportInstallsWorkoutAndMedia() = runBlocking {
        syncEngine.ensureSeedLoaded()

        val zipBytes = ByteArrayOutputStream().use { baos ->
            ZipOutputStream(baos).use { zos ->
                zos.putNextEntry(ZipEntry("manifest.json"))
                zos.write(
                    """
                    {
                      "version": "1.2.0",
                      "catalogVersion": 3,
                      "releaseNotes": "Offline ZIP pack",
                      "exercises": [
                        {
                          "id": "zip-added-squat",
                          "name": "Pendulum Squat Machine",
                          "muscleGroup": "quads-glutes",
                          "equipment": "machine",
                          "videoPath": "media/zip-added-squat.mp4"
                        }
                      ]
                    }
                    """.trimIndent().toByteArray()
                )
                zos.closeEntry()

                zos.putNextEntry(ZipEntry("media/zip-added-squat.mp4"))
                zos.write("ZIP_MP4_DATA".toByteArray())
                zos.closeEntry()
            }
            baos.toByteArray()
        }

        val outcome = syncEngine.importZipStream(ByteArrayInputStream(zipBytes))
        assertTrue(outcome is SyncOutcome.Updated)
        assertEquals(201, db.catalogDao().countActiveExercises())
        assertNotNull(mediaResolver.resolveVideo("zip-added-squat"))
    }
}

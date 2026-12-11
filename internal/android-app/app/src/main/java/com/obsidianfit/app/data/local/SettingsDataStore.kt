package com.obsidianfit.app.data.local

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import com.obsidianfit.app.data.model.AppSettings
import com.obsidianfit.app.data.model.DEFAULT_SYNC_BASE_URL
import com.obsidianfit.app.data.model.RemoteAppUpdateDto
import com.obsidianfit.app.data.model.WeeklyCadence
import com.obsidianfit.app.data.model.WeightUnit
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import kotlinx.serialization.json.Json

private val Context.obsidianDataStore: DataStore<Preferences> by preferencesDataStore(name = "obsidian_fit_settings")

class SettingsDataStore(
    private val context: Context,
    private val json: Json = Json { ignoreUnknownKeys = true },
) {
    private object Keys {
        val SYNC_MANIFEST_URL = stringPreferencesKey("sync_manifest_url")
        val SYNC_ACCESS_TOKEN = stringPreferencesKey("sync_access_token")
        val CATALOG_VERSION_LABEL = stringPreferencesKey("catalog_version_label")
        val CATALOG_VERSION_NUMBER = intPreferencesKey("catalog_version_number")
        val CATALOG_ETAG = stringPreferencesKey("catalog_etag")
        val LAST_SYNCED_AT = longPreferencesKey("last_synced_at")
        val LAST_SYNC_NOTES = stringPreferencesKey("last_sync_notes")
        val WEIGHT_UNIT = stringPreferencesKey("weight_unit")
        val REST_OVERRIDE_SEC = intPreferencesKey("rest_override_sec")
        val WEEKLY_CADENCE = stringPreferencesKey("weekly_cadence")
        val APP_UPDATE_JSON = stringPreferencesKey("app_update_json")
        val BUNDLED_SEED_APPLIED_VERSION = intPreferencesKey("bundled_seed_applied_version")
    }

    val settingsFlow: Flow<AppSettings> = context.obsidianDataStore.data.map { prefs ->
        val updateDto = prefs[Keys.APP_UPDATE_JSON]?.takeIf { it.isNotBlank() }?.let { raw ->
            runCatching { json.decodeFromString<RemoteAppUpdateDto>(raw) }.getOrNull()
        }
        AppSettings(
            syncManifestUrl = prefs[Keys.SYNC_MANIFEST_URL] ?: DEFAULT_SYNC_BASE_URL,
            syncAccessToken = prefs[Keys.SYNC_ACCESS_TOKEN].orEmpty(),
            catalogVersionLabel = prefs[Keys.CATALOG_VERSION_LABEL] ?: "2.0.0",
            catalogVersionNumber = prefs[Keys.CATALOG_VERSION_NUMBER] ?: 3,
            catalogEtag = prefs[Keys.CATALOG_ETAG].orEmpty(),
            lastSyncedAtMillis = prefs[Keys.LAST_SYNCED_AT] ?: 0L,
            lastSyncNotes = prefs[Keys.LAST_SYNC_NOTES] ?: "v2.0.0 bundled · 200 exercises & 200 3D loops ready offline",
            weightUnit = WeightUnit.fromString(prefs[Keys.WEIGHT_UNIT]),
            restTimerOverrideSeconds = prefs[Keys.REST_OVERRIDE_SEC] ?: 0,
            weeklyCadence = WeeklyCadence.fromString(prefs[Keys.WEEKLY_CADENCE]),
            availableAppUpdate = updateDto,
        )
    }

    suspend fun getCurrentSettings(): AppSettings = settingsFlow.first()

    suspend fun getBundledSeedAppliedVersion(): Int =
        context.obsidianDataStore.data.first()[Keys.BUNDLED_SEED_APPLIED_VERSION] ?: 0

    suspend fun markBundledSeedApplied(
        seedVersionNumber: Int,
        versionLabel: String,
        exerciseCount: Int,
    ) {
        context.obsidianDataStore.edit { prefs ->
            prefs[Keys.BUNDLED_SEED_APPLIED_VERSION] = seedVersionNumber
            val currentCatalogNum = prefs[Keys.CATALOG_VERSION_NUMBER] ?: 0
            if (currentCatalogNum < seedVersionNumber) {
                prefs[Keys.CATALOG_VERSION_LABEL] = versionLabel
                prefs[Keys.CATALOG_VERSION_NUMBER] = seedVersionNumber
                prefs[Keys.CATALOG_ETAG] = ""
                prefs[Keys.LAST_SYNC_NOTES] = "v$versionLabel bundled · $exerciseCount exercises & $exerciseCount 3D loops ready offline"
            }
        }
    }

    suspend fun updateSyncConfig(url: String, token: String) {
        context.obsidianDataStore.edit { prefs ->
            prefs[Keys.SYNC_MANIFEST_URL] = url.trim()
            prefs[Keys.SYNC_ACCESS_TOKEN] = token.trim()
        }
    }

    suspend fun recordSyncResult(
        versionLabel: String,
        versionNumber: Int,
        etag: String,
        syncedAtMillis: Long,
        notes: String,
        appUpdate: RemoteAppUpdateDto?,
    ) {
        context.obsidianDataStore.edit { prefs ->
            prefs[Keys.CATALOG_VERSION_LABEL] = versionLabel
            prefs[Keys.CATALOG_VERSION_NUMBER] = versionNumber
            prefs[Keys.CATALOG_ETAG] = etag
            prefs[Keys.LAST_SYNCED_AT] = syncedAtMillis
            prefs[Keys.LAST_SYNC_NOTES] = notes
            if (appUpdate != null) {
                prefs[Keys.APP_UPDATE_JSON] = json.encodeToString(RemoteAppUpdateDto.serializer(), appUpdate)
            } else {
                prefs.remove(Keys.APP_UPDATE_JSON)
            }
        }
    }

    suspend fun setWeightUnit(unit: WeightUnit) {
        context.obsidianDataStore.edit { it[Keys.WEIGHT_UNIT] = unit.name }
    }

    suspend fun setRestTimerOverride(seconds: Int) {
        context.obsidianDataStore.edit { it[Keys.REST_OVERRIDE_SEC] = seconds.coerceIn(0, 300) }
    }

    suspend fun setWeeklyCadence(cadence: WeeklyCadence) {
        context.obsidianDataStore.edit { it[Keys.WEEKLY_CADENCE] = cadence.name }
    }
}

# Distribution and release requirements

Status: GitHub distribution; F-Droid preparation only
Last verified: 2026-12-10
Authoritative sources: [Android build](../internal/android-app/app/build.gradle.kts), [Android manifest](../internal/android-app/app/src/main/AndroidManifest.xml), [sync code](../internal/android-app/app/src/main/java/com/obsidianfit/app/data/sync/CatalogSyncEngine.kt), [update screen](../internal/android-app/app/src/main/java/com/obsidianfit/app/ui/screens/UpdatesHistoryScreen.kt), [sync tests](../internal/android-app/app/src/test/java/com/obsidianfit/app/data/sync/CatalogSyncEngineTest.kt), [selection tests](../internal/android-app/app/src/test/java/com/obsidianfit/app/domain/WorkoutSelectionEngineTest.kt), [F-Droid inclusion policy](https://f-droid.org/docs/Inclusion_Policy/), [F-Droid submission guide](https://f-droid.org/docs/Submitting_to_F-Droid_Quick_Start_Guide/)

## GitHub release

The app is version `1.2.0`, version code `5`, application ID `com.obsidianfit.app`, with minimum Android API level 26. The bundled catalog is version `2.0.0`, catalog version number `3`, with 200 exercises and 400 media files. The GitHub release APK is built from this source and signed locally with the original private release key. Its signing certificate matches the original v1.0.0 release. This verifies signing continuity; it is not a claim of independently verified reproducible builds.

Keep APK files in GitHub release assets. Keep private signing files, passwords, personal project notes, and generated build output outside Git history.

Run `./gradlew testDebugUnitTest assembleRelease` from `internal/android-app` before a source release. Gradle supplies the repository root to the catalog integration tests. They serve the checked-in root catalog and media over a local test server and generate a ZIP from those same files for the import test. They do not require an original cloud workspace or a downloaded release archive.

The v1.0.0 source release passes 18 tests. The v1.2.0 test suite has 50 tests for catalog sync, selection, progression, timers, database migration, saved sessions, media playback, UI behavior, and screen rendering. The v1.1.0 catalog fixture is checked into `app/src/test/resources/catalog-v1.1.0.json` so the upgrade test does not require an external backup file. Validation results for v1.2.0 are recorded with the GitHub release. No physical-device install test or F-Droid build is recorded.

The v1.2.0 upload passes all 50 tests, the release build, and release lint checks. All 400 media file hashes and byte sizes match the root manifest and the bundled media copies. Both the remote and bundled catalog checksums match their manifests. The signed APK contains the public 200-exercise catalog and metadata license notices, and its signing certificate matches the original release.

Database schema version 2 adds exercise metadata, session duration, effort feedback, and an active-session draft table. Migration from schema version 1 preserves existing preferences and workout logs. On an existing v1.1.0 database, bundled catalog loading adds the 116 new exercises while preserving user history and preferences. [Migration and upgrade tests](../internal/android-app/app/src/test/java/com/obsidianfit/app/data/local/DatabaseMigrationAndDraftTest.kt) cover both upgrade paths.

The APK and catalog ZIP include the [third-party metadata notices](../LICENSES/README.md). Keep those notices with future redistributed metadata.

## Release signing

The Gradle build reads `internal/android-app/signing.properties` by default. You can supply another path with `-PsigningProperties=/absolute/path/to/signing.properties`. An unsigned release APK is the default when no signing key is configured. It does not use the debug key as a fallback.

The private properties file needs these keys:

```properties
storeFile=/absolute/path/to/private-release-key.jks
storePassword=YOUR_LOCAL_STORE_PASSWORD
keyAlias=YOUR_LOCAL_KEY_ALIAS
keyPassword=YOUR_LOCAL_KEY_PASSWORD
```

Do not commit this file or the keystore. Back up the original key and passwords securely. Android requires the same signing certificate to update an existing installation without a reinstall.

## F-Droid status

The app has not been submitted to or accepted by F-Droid. Store metadata is prepared in `fastlane/metadata/android/en-US/`. This is preparation, not a store listing.

The current source declares no Google Play Services, Firebase, analytics, or advertising SDK dependency. F-Droid still needs to audit all dependencies and assets and build the application with its own free software toolchain.

Before submission:

1. Establish eligibility under the current inclusion policy. It normally requires at least three months of public development. Exceptions include proven users, an author who maintains another F-Droid app, or an event-specific app. Do not assume an exception has been granted.
2. Document the origin and redistribution license of all mannequin assets, morph targets, rendered media, and other third-party content. `internal/blender/assets/base.obj` and `internal/blender/assets/weights.game_engine.json` contain CC0 declarations. The imported project does not contain a complete asset provenance record.
3. Disable the APK self-updater in an F-Droid build, or add the explicit opt-in explanation required by the inclusion policy. The current update screen has an Install button but does not explain that an external APK bypasses F-Droid checks. Catalog and media updates are separate from APK updates.
4. Review the optional YouTube reference links and remote services for applicable F-Droid Anti-Features. The app bundles exercise media and supports a configurable catalog URL and ZIP imports.
5. Test F-Droid build metadata for `internal/android-app/app`, Gradle release, JDK 17, and Android SDK 35. Run `fdroid lint` and an isolated `fdroid build`. Passing local Gradle tests alone is not F-Droid approval.
6. Decide whether to use F-Droid signing or a verified reproducible build that preserves the existing signing certificate. Different certificates require a reinstall when switching distributions.
7. Submit a request for packaging or a tested merge request to F-Droid, then address the maintainers' review. Publication occurs only after acceptance and a successful F-Droid build.

GitHub Releases provides direct APK downloads while these requirements remain open.

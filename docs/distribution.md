# Distribution and release requirements

Status: GitHub distribution; F-Droid preparation only
Last verified: 2026-12-11
Authoritative sources: [Android build](../internal/android-app/app/build.gradle.kts), [Android manifest](../internal/android-app/app/src/main/AndroidManifest.xml), [sync code](../internal/android-app/app/src/main/java/com/obsidianfit/app/data/sync/CatalogSyncEngine.kt), [update screen](../internal/android-app/app/src/main/java/com/obsidianfit/app/ui/screens/UpdatesHistoryScreen.kt), [sync tests](../internal/android-app/app/src/test/java/com/obsidianfit/app/data/sync/CatalogSyncEngineTest.kt), [selection tests](../internal/android-app/app/src/test/java/com/obsidianfit/app/domain/WorkoutSelectionEngineTest.kt), [F-Droid inclusion policy](https://f-droid.org/docs/Inclusion_Policy/), [F-Droid submission guide](https://f-droid.org/docs/Submitting_to_F-Droid_Quick_Start_Guide/), [release workflow](../.github/workflows/publish-apk-update.yml), [APK publisher](../internal/scripts/publish-apk-update.py), [publisher tests](../internal/scripts/test_publish_apk_update.py)

## GitHub release

The app is version `1.2.0`, version code `5`, application ID `com.obsidianfit.app`, with minimum Android API level 26. The bundled catalog is version `2.0.0`, catalog version number `3`, with 200 exercises and 400 media files. The GitHub release APK is built from this source and signed locally with the original private release key. Its signing certificate matches the original v1.0.0 release. This verifies signing continuity; it is not a claim of independently verified reproducible builds.

Keep APK files in GitHub release assets. Keep private signing files, passwords, personal project notes, and generated build output outside Git history.

Run `./gradlew testDebugUnitTest assembleRelease` from `internal/android-app` before a source release. Gradle supplies the repository root to the catalog integration tests. They serve the checked-in root catalog and media over a local test server and generate a ZIP from those same files for the import test. They do not require an original cloud workspace or a downloaded release archive.

The v1.0.0 source release passes 18 tests. The v1.2.0 test suite has 50 tests for catalog sync, selection, progression, timers, database migration, saved sessions, media playback, UI behavior, and screen rendering. The v1.1.0 catalog fixture is checked into `app/src/test/resources/catalog-v1.1.0.json` so the upgrade test does not require an external backup file. Validation results for v1.2.0 are recorded with the GitHub release. No physical-device install test or F-Droid build is recorded.

The v1.2.0 upload passes all 50 tests, the release build, and release lint checks. All 400 media file hashes and byte sizes match the root manifest and the bundled media copies. Both the remote and bundled catalog checksums match their manifests. The signed APK contains the public 200-exercise catalog and metadata license notices, and its signing certificate matches the original release.

Database schema version 2 adds exercise metadata, session duration, effort feedback, and an active-session draft table. Migration from schema version 1 preserves existing preferences and workout logs. On an existing v1.1.0 database, bundled catalog loading adds the 116 new exercises while preserving user history and preferences. [Migration and upgrade tests](../internal/android-app/app/src/test/java/com/obsidianfit/app/data/local/DatabaseMigrationAndDraftTest.kt) cover both upgrade paths.

The APK and catalog ZIP include the [third-party metadata notices](../LICENSES/README.md). Keep those notices with future redistributed metadata.

## Publishing an APK update

The root `manifest.json` contains an `appUpdate` object with `latestVersionCode`, `latestVersionName`, `apkUrl`, `apkSha256`, and `notes`. The current entry advertises the existing v1.2.0 release, version code 5. This activates update discovery in older installed versions. Version 1.2.0 does not offer itself as an update.

The existing app checks the configured manifest on startup and from **Updates & History**. It saves the update entry even when the catalog version has not changed. HTTP 304 responses retain the saved notice. APK downloads verify the advertised checksum before exposing the file to Android's installer. The user taps **Install** and confirms Android's installation prompt. The first install from the app can require Android's permission to install unknown apps. Package identity and the original signing key remain unchanged for app upgrades.

For each future release:

1. Increase the Android `versionCode` and `versionName`. Commit the source and the corresponding Fastlane changelog.
2. Build and test the release. Sign the APK locally with the original private key.
3. Create a matching `v<versionName>` Git tag. Publish a stable GitHub release with exactly one signed APK attached. Use a draft while uploading its files, then publish it. `gh release create` handles this order when assets are supplied.
4. Check the **Publish APK update notice** workflow. It downloads a fixed source snapshot from `main` and the published APK, verifies the package name, version, original signing certificate, GitHub asset checksum, and byte size, then commits only `manifest.json` to `main` through the GitHub contents API. It supplies the original manifest blob SHA, so a concurrent manifest change causes a conflict instead of being overwritten.

The workflow uses [GitHub's published release event](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#release) and a repository `GITHUB_TOKEN` with contents write permission. It requires no signing secret. Publish through the GitHub UI or an authenticated CLI. Releases made by another workflow using only `GITHUB_TOKEN` do not start another release workflow under [GitHub's token event rules](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow#triggering-a-workflow-from-a-workflow); that release job must run the publisher itself or use a supported dispatch.

For a release created before this workflow existed, run:

```sh
gh workflow run publish-apk-update.yml -f tag=v1.2.0
```

The workflow rejects drafts, prereleases, missing or multiple APKs, wrong package names or signing certificates, version/tag mismatches, checksum or size mismatches, downgrades, and reuse of a version code for a different APK. Repeating it for the same APK is safe and produces no extra commit. The publisher keeps catalog versions, catalog checksums, media entries, and the bundled seed manifest unchanged. The changed root manifest gets a new HTTP ETag, so an app-only release does not need a catalog version increase.

The publisher uses Android SDK build-tools 35.0.0 to inspect APKs. Its local command is:

```sh
python3 internal/scripts/publish-apk-update.py \
  --release-json /path/to/github-release.json \
  --apk /path/to/obsidian-fit-v1.2.0.apk \
  --sdk-root /path/to/android-sdk
```

The JSON input is the GitHub REST response from `repos/texzone/obsidian-fitness/releases/tags/v1.2.0`. The publisher reads release notes from the changelog for the APK version code, with the release name as a fallback. Run `python3 -m unittest discover -s internal/scripts -p 'test_publish_apk_update.py' -v` for publisher checks. [Catalog sync tests](../internal/android-app/app/src/test/java/com/obsidianfit/app/data/sync/CatalogSyncEngineTest.kt) cover update discovery, HTTP 304 persistence, successful APK downloads, and checksum rejection. The update activation change passes all 53 app tests and five publisher tests. The publisher also verifies the actual v1.2.0 release APK locally, and a repeat run leaves the manifest unchanged. A phone install test is still separate from these automated checks.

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

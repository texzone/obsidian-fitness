# Obsidian Fit

Obsidian Fit is a native Android workout app for a commercial gym. App version 1.2.0 includes 200 exercises, 3D exercise videos, four workout splits, exercise preferences, set logs, and local workout history.

The app supports tap-based weight and rep entry, saved workout sessions, a clock-based rest timer, progression suggestions, optional effort feedback, and a workout calendar with session details. The catalog includes target muscles, compound or isolation tags, and search aliases.

[Download the Android APK](https://github.com/texzone/obsidian-fitness/releases/latest)

Android 8.0 or later is required. Download the APK to your phone, open it, and allow your browser or file manager to install the app when Android asks. Keep the release signing key unchanged for future app updates.

## Repository contents

- `internal/android-app/`: Kotlin, Jetpack Compose, Room, and DataStore app source, bundled exercise media, Gradle wrapper, and tests.
- `catalog.json`: Exercise catalog, workout splits, form cues, and video references.
- `manifest.json`: Catalog and media paths, versions, byte sizes, and SHA-256 checksums.
- `media/`: 200 MP4 exercise videos and 200 WebP images.
- `internal/blender/`: Blender scripts and mannequin assets used to produce the exercise media. Some batch scripts retain paths from the original rendering environment.
- `internal/scripts/lookup-exercise-seed.py`: Text-only exercise metadata lookup helper. Its `--help` option describes usage and cache settings.
- `internal/scripts/publish-apk-update.py`: Verifies a published release APK and updates the live app update notice.
- `LICENSES/`: Third-party metadata notices, also bundled in the APK assets.
- `docs/`: Workout catalog guide, screenshots, and [release requirements](docs/distribution.md).
- `fastlane/metadata/android/en-US/`: App description, screenshots, and changelog for future store submissions.

## Build and test

Install JDK 17 and Android SDK platform 35. Set `ANDROID_HOME` to your SDK directory, or create an untracked `internal/android-app/local.properties` with `sdk.dir` set to that directory.

```sh
cd internal/android-app
./gradlew testDebugUnitTest
./gradlew assembleDebug
./gradlew assembleRelease
```

The release build produces an unsigned APK unless a private signing properties file is supplied. See [release signing](docs/distribution.md#release-signing). The debug build uses a separate application ID, `com.obsidianfit.app.debug`.

## Catalog sync

The app starts with the bundled catalog and media. Its default remote catalog is:

```text
https://raw.githubusercontent.com/texzone/obsidian-fitness/main/manifest.json
```

The sync code supports HTTP ETags and SHA-256 checks. Checksums detect changes or damage; this manifest has no cryptographic signature. Catalog sync preserves the separate exercise preferences and workout logs. The app also supports ZIP imports and a configurable sync URL.

When you change catalog or media files, update the corresponding checksums and byte sizes in `manifest.json` and increase the catalog version. Keep the catalog and media files at these root paths so installed apps can find them.

## App updates

The app checks the configured manifest on startup. If `appUpdate.latestVersionCode` is newer than the installed version, **Updates & History** shows an **Install** button. The app downloads the release APK, checks its SHA-256 checksum, and opens Android's installer. Confirm the installation. Android can first ask you to allow Obsidian Fit to install apps.

The live manifest advertises app version 1.2.0, version code 5. Older versions can use this update path without a new setup APK. Version 1.2.0 shows no update notice until a newer version is published.

The [release workflow](.github/workflows/publish-apk-update.yml) updates the live manifest after a stable GitHub release is published. It verifies the APK version, package name, original signing certificate, asset checksum, and size. No private signing key is stored in GitHub Actions. See the [release procedure](docs/distribution.md#publishing-an-apk-update).

## License

Project code uses the existing [Apache License 2.0](LICENSE). See [metadata attribution](LICENSES/README.md) for third-party metadata notices. Preserve third-party asset notices. The F-Droid preparation notes describe the remaining asset provenance checks.

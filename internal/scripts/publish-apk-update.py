#!/usr/bin/env python3
"""Advertise a verified, published GitHub release APK in the live manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = "texzone/obsidian-fitness"
PACKAGE_NAME = "com.obsidianfit.app"
SIGNING_CERTIFICATE = "012687506040d433568e22236346be4ffcbe8ebecebab18c38fe66924836f577"


def inspect_apk(apk: Path, sdk_root: Path) -> tuple[str, int, str, str]:
    tools = sdk_root / "build-tools" / "35.0.0"
    badging = subprocess.check_output([str(tools / "aapt2"), "dump", "badging", str(apk)], text=True)
    package_line = next(line for line in badging.splitlines() if line.startswith("package:"))
    fields = dict(re.findall(r"(\w+)='([^']*)'", package_line))
    verification = subprocess.check_output(
        [str(tools / "apksigner"), "verify", "--print-certs", str(apk)], text=True
    )
    certificates = re.findall(r"certificate SHA-256 digest: ([0-9a-f]+)", verification)
    if len(certificates) != 1:
        raise ValueError("Expected one APK signing certificate")
    return fields["name"], int(fields["versionCode"]), fields["versionName"], certificates[0]


def make_update(manifest: dict, release: dict, apk: Path, info: tuple[str, int, str, str], notes: str) -> dict:
    package_name, version_code, version_name, certificate = info
    if release.get("draft") or release.get("prerelease"):
        raise ValueError("Only published stable releases can be advertised")
    if package_name != PACKAGE_NAME or certificate != SIGNING_CERTIFICATE:
        raise ValueError("APK package name or signing certificate does not match Obsidian Fit")
    if version_code <= 0 or not re.fullmatch(r"\d+\.\d+\.\d+", version_name):
        raise ValueError("Expected a positive version code and a stable semantic version")
    tag = release["tag_name"]
    if tag != "v" + version_name:
        raise ValueError("Release tag does not match the version inside the APK")
    assets = [a for a in release["assets"] if a["name"].endswith(".apk")]
    if len(assets) != 1 or assets[0]["name"] != apk.name:
        raise ValueError("Expected exactly one release APK matching the local file")
    asset = assets[0]
    expected_url = f"https://github.com/{REPOSITORY}/releases/download/{quote(tag, safe='')}/{quote(apk.name, safe='')}"
    if asset.get("state") != "uploaded" or asset["browser_download_url"] != expected_url:
        raise ValueError("APK is not an uploaded asset of this GitHub repository")
    digest = hashlib.sha256(apk.read_bytes()).hexdigest()
    if asset.get("digest") != "sha256:" + digest or asset["size"] != apk.stat().st_size:
        raise ValueError("Downloaded APK does not match the GitHub asset checksum and size")
    update = {
        "latestVersionCode": version_code,
        "latestVersionName": version_name,
        "apkUrl": expected_url,
        "apkSha256": digest,
        "notes": notes.strip(),
    }
    previous = manifest.get("appUpdate")
    if previous:
        if previous["latestVersionCode"] > version_code:
            raise ValueError("Refusing to advertise an older app version")
        if previous["latestVersionCode"] == version_code:
            for key in ("latestVersionName", "apkUrl", "apkSha256"):
                if previous[key] != update[key]:
                    raise ValueError("A version code cannot be reused for a different APK")
    return update


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-json", type=Path, required=True, help="GitHub REST release response")
    parser.add_argument("--apk", type=Path, required=True, help="Downloaded release APK")
    parser.add_argument("--manifest", type=Path, default=ROOT / "manifest.json")
    parser.add_argument("--sdk-root", type=Path, default=os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT"))
    args = parser.parse_args()
    if args.sdk_root is None:
        parser.error("Set ANDROID_HOME or supply --sdk-root; build-tools 35.0.0 are required")
    manifest = json.loads(args.manifest.read_text())
    release = json.loads(args.release_json.read_text())
    info = inspect_apk(args.apk, args.sdk_root)
    changelog = ROOT / f"fastlane/metadata/android/en-US/changelogs/{info[1]}.txt"
    notes = changelog.read_text() if changelog.exists() else release.get("name") or info[2]
    update = make_update(manifest, release, args.apk, info, notes)
    if manifest.get("appUpdate") == update:
        print(f"APK update metadata already matches {release['tag_name']}")
        return
    manifest["appUpdate"] = update
    args.manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(f"Wrote verified APK update metadata for {release['tag_name']}")


if __name__ == "__main__":
    main()

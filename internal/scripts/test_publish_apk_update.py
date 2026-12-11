import copy
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest


spec = importlib.util.spec_from_file_location("publisher", Path(__file__).with_name("publish-apk-update.py"))
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class PublishApkUpdateTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.apk = Path(self.directory.name) / "obsidian-fit-v1.2.0.apk"
        self.apk.write_bytes(b"test-release-payload")
        self.info = (publisher.PACKAGE_NAME, 5, "1.2.0", publisher.SIGNING_CERTIFICATE)
        self.release = {
            "draft": False,
            "prerelease": False,
            "tag_name": "v1.2.0",
            "assets": [{
                "name": self.apk.name,
                "state": "uploaded",
                "size": self.apk.stat().st_size,
                "digest": "sha256:" + hashlib.sha256(self.apk.read_bytes()).hexdigest(),
                "browser_download_url": "https://github.com/texzone/obsidian-fitness/releases/download/v1.2.0/" + self.apk.name,
            }],
        }

    def update(self, manifest=None, release=None, info=None):
        return publisher.make_update(manifest or {}, release or self.release, self.apk, info or self.info, "New release")

    def test_valid_release_is_idempotent_and_does_not_change_catalog_fields(self):
        manifest = {"catalogVersion": 3, "catalogSha256": "catalog-hash", "media": [{"id": "exercise"}]}
        original = copy.deepcopy(manifest)
        update = self.update(manifest)
        self.assertEqual(original, manifest)
        self.assertEqual(5, update["latestVersionCode"])
        self.assertEqual(hashlib.sha256(self.apk.read_bytes()).hexdigest(), update["apkSha256"])
        manifest["appUpdate"] = update
        self.assertEqual(update, self.update(manifest))

    def test_tampered_or_incomplete_assets_are_rejected(self):
        for field, value in [("digest", "sha256:" + "0" * 64), ("size", 1), ("state", "new"), ("browser_download_url", "https://example.com/app.apk")]:
            with self.subTest(field=field):
                release = copy.deepcopy(self.release)
                release["assets"][0][field] = value
                with self.assertRaises(ValueError):
                    self.update(release=release)

    def test_wrong_package_signer_or_release_tag_is_rejected(self):
        for info in [("com.other.app", 5, "1.2.0", self.info[3]), (self.info[0], 5, "1.2.0", "0" * 64), (self.info[0], 5, "1.3.0", self.info[3])]:
            with self.subTest(info=info), self.assertRaises(ValueError):
                self.update(info=info)

    def test_drafts_prereleases_and_multiple_apks_are_rejected(self):
        for field in ("draft", "prerelease", "assets"):
            release = copy.deepcopy(self.release)
            release[field] = release["assets"] * 2 if field == "assets" else True
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.update(release=release)

    def test_downgrades_and_reused_version_codes_are_rejected(self):
        previous = self.update()
        previous["latestVersionCode"] = 6
        with self.assertRaises(ValueError):
            self.update({"appUpdate": previous})
        previous["latestVersionCode"] = 5
        previous["apkSha256"] = "0" * 64
        with self.assertRaises(ValueError):
            self.update({"appUpdate": previous})


if __name__ == "__main__":
    unittest.main()

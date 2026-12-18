import configparser
import hashlib
import json
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# SHA-256 prefixes (len -> set of 16-char prefixes) for redacted personal tokens
FORBIDDEN_HASHES = {
    4: {"8fe3c31fc2ff46f4"},
    5: {"000e02e40e441be7"},
    7: {"65c3f75641b22925"},
    9: {"48fe13d42d2e7644"},
    13: {"ab554d719709af15"},
}
CDN_HOST = "fonts." + "googleapis.com"
HOME_PREFIX_RE = re.compile(r"/" + r"users/[a-z0-9._-]+")
SHIPPABLE_EXTS = (".py", ".html", ".json", ".ini", ".md", ".sh", ".bat", ".command", ".txt", ".yml")


class TestScaffolding(unittest.TestCase):
    def test_config_json_exists_with_generic_defaults(self):
        cfg_path = os.path.join(ROOT, "drinkcam_server", "config.json")
        with open(cfg_path, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
        self.assertEqual(cfg["couple"], "Alex & Jordan")
        self.assertIn("slideshow", cfg)
        for key in ("drink", "kiss", "toast"):
            self.assertIn(key, cfg["scenes"])


class TestRepoAudit(unittest.TestCase):
    def test_no_personal_data_or_cdn_in_shippable_files(self):
        roots = [
            os.path.join(ROOT, "README.md"),
            os.path.join(ROOT, "README.zh-TW.md"),
            os.path.join(ROOT, "LICENSE"),
            os.path.join(ROOT, ".gitignore"),
            os.path.join(ROOT, "standby.html"),
            os.path.join(ROOT, "drink_cam_overlay_v3.html"),
            os.path.join(ROOT, "obs"),
            os.path.join(ROOT, "docs"),
            os.path.join(ROOT, "drinkcam_server"),
            os.path.join(ROOT, "tests"),
        ]
        checked = 0
        for item in roots:
            if os.path.isfile(item):
                files = [item]
            elif os.path.isdir(item):
                files = []
                for dirpath, _, filenames in os.walk(item):
                    for fn in filenames:
                        if fn.endswith(SHIPPABLE_EXTS):
                            files.append(os.path.join(dirpath, fn))
            else:
                self.fail("Missing expected shippable path: %s" % item)
            for fp in files:
                checked += 1
                with open(fp, "r", encoding="utf-8", errors="ignore") as fh:
                    text = fh.read().lower()
                self.assertNotIn(CDN_HOST, text, msg="Forbidden CDN found in %s" % fp)
                self.assertIsNone(HOME_PREFIX_RE.search(text), msg="Local home path found in %s" % fp)
                for length, digests in FORBIDDEN_HASHES.items():
                    for i in range(0, max(0, len(text) - length + 1)):
                        h = hashlib.sha256(text[i:i + length].encode("utf-8")).hexdigest()[:16]
                        self.assertNotIn(h, digests, msg="Forbidden personal token hash in %s" % fp)
        self.assertGreaterEqual(checked, 18)

    def test_obs_templates_valid_and_sanitized(self):
        scene_path = os.path.join(ROOT, "obs", "Wedding_Stream_Scene.json")
        with open(scene_path, "r", encoding="utf-8") as fh:
            raw = fh.read()
        scene = json.loads(raw)
        self.assertIn("http://127.0.0.1:8787/overlay.html", raw)
        self.assertIn("http://127.0.0.1:8787/slideshow.html", raw)
        self.assertIn("YOUR_SRT_SERVER_IP", raw)
        scene_names = [s.get("name") for s in scene.get("scene_order", [])]
        self.assertEqual(scene_names, ["Slideshow", "Wedding Standby", "Cam 1", "Cam 2"])

        prof_path = os.path.join(ROOT, "obs", "Wedding_Stream_Profile.ini")
        cp = configparser.ConfigParser()
        cp.read(prof_path, encoding="utf-8")
        self.assertEqual(cp.get("Video", "BaseCX"), "1920")
        self.assertEqual(cp.get("Video", "OutputCX"), "1920")
        self.assertEqual(cp.get("Video", "OutputCY"), "1080")

    def test_readme_includes_obs_setup_guide(self):
        for fname, marker in (("README.md", "Shutdown source when not visible"), ("README.zh-TW.md", "不可見時關閉來源")):
            readme_path = os.path.join(ROOT, fname)
            with open(readme_path, "r", encoding="utf-8") as fh:
                md = fh.read()
            for expected in (
                "http://127.0.0.1:8787/overlay.html",
                "http://127.0.0.1:8787/slideshow.html",
                "1920",
                "1080",
                marker,
                "Cam 1",
                "Cam 2",
                "Slideshow",
                "config.json",
            ):
                self.assertIn(expected, md, msg="%s missing %s" % (fname, expected))


if __name__ == "__main__":
    unittest.main()

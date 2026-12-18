import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRV_DIR = os.path.join(ROOT, "drinkcam_server")
sys.path.insert(0, SRV_DIR)

import server  # noqa: E402


class TestOverlayContract(unittest.TestCase):
    def test_overlay_dynamic_config_and_no_cdn(self):
        path = os.path.join(SRV_DIR, "overlay.html")
        with open(path, "r", encoding="utf-8") as fh:
            html = fh.read()
        self.assertNotIn("fonts." + "googleapis.com", html.lower())
        self.assertIn("applyConfig", html)
        self.assertIn("m.type === 'config'", html)
        self.assertIn("m.config", html)
        self.assertIn("clinkLabel", html)
        self.assertNotIn(".innerHTML", html)
        self.assertTrue(re.search(r"textContent\s*=", html))


class TestSlideshowContract(unittest.TestCase):
    def test_slideshow_html_structure_sync_and_empty_state(self):
        path = os.path.join(SRV_DIR, "slideshow.html")
        with open(path, "r", encoding="utf-8") as fh:
            html = fh.read()
        self.assertNotIn("fonts." + "googleapis.com", html.lower())
        self.assertIn("/events?role=slideshow", html)
        self.assertIn("/photos", html)
        self.assertIn("fonts/cinzel-latin-700-normal.woff2", html)
        self.assertIn("fonts/noto-serif-tc-chinese-traditional-600-normal.woff2", html)
        self.assertIn("applyConfig", html)
        self.assertIn("emptyState", html)
        self.assertIn("emptyFooter", html)
        self.assertIn("standby.footer", html)
        self.assertIn("body.empty .header-box", html)
        self.assertIn("body.empty .footer-box", html)
        self.assertIn("JSON.stringify(slides[m.slideIndex]) !== JSON.stringify(m.slidePhotos)", html)
        self.assertNotIn("fetchPhotos(currentIdx)", html)
        self.assertNotIn("slideBadge", html)
        self.assertIn("slide-pair", html)
        self.assertIn("slidePhotos", html)
        self.assertIn("data.slides", html)
        self.assertIn("ArrowRight", html)
        self.assertIn("ArrowLeft", html)
        self.assertNotIn(".innerHTML", html)

    def test_demo_photos_present(self):
        photos_dir = os.path.join(SRV_DIR, "photos")
        demos = sorted(
            fn for fn in os.listdir(photos_dir)
            if fn.startswith("demo-") and fn.lower().endswith((".jpg", ".jpeg", ".png"))
        )
        self.assertGreaterEqual(len(demos), 3)


class TestConsoleContract(unittest.TestCase):
    def test_console_slideshow_and_text_editor_and_cue_contract(self):
        path = os.path.join(SRV_DIR, "console.html")
        with open(path, "r", encoding="utf-8") as fh:
            html = fh.read()
        self.assertNotIn(".innerHTML", html)
        for token in (
            "slide_play",
            "slide_pause",
            "slide_prev",
            "slide_next",
            "slide_reload",
            "slide_interval",
            "config_set",
            "m.slideshows",
            "m.pct",
        ):
            self.assertIn(token, html)

        # Verify every cmd literal referenced by console.html is valid on server.py
        cmds = set(re.findall(r"cmd:\s*'([a-z_]+)'", html))
        self.assertGreaterEqual(len(cmds), 12)
        sample_args = {
            "scene": {"name": "drink"},
            "visible": {"on": True},
            "drink_start": {"seconds": 5},
            "drink_set": {"pct": 50},
            "kiss_count": {"seconds": 3},
            "toast_charge": {"seconds": 3},
            "clink": {"label": "CHEERS!"},
            "slide_interval": {"seconds": 8},
            "config_set": {"config": {"couple": "Alex & Jordan"}},
        }
        for c in cmds:
            payload = {"cmd": c}
            payload.update(sample_args.get(c, {}))
            validated = server.validate_command(payload)
            self.assertEqual(validated["cmd"], c)


if __name__ == "__main__":
    unittest.main()

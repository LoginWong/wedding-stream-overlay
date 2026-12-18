import http.client
import json
import os
import struct
import sys
import tempfile
import threading
import time
import unittest
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SERVER_DIR = os.path.join(ROOT, "drinkcam_server")
sys.path.insert(0, SERVER_DIR)

import server  # noqa: E402


def _make_png(w, h):
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")


def _make_jpeg_sof0(w, h, orientation=None):
    parts = [b"\xff\xd8"]
    if orientation is not None:
        # Minimal APP1 Exif header (little-endian TIFF with 1 IFD0 tag: 0x0112 SHORT orientation)
        tiff = (
            b"II*\x00"
            + struct.pack("<I", 8)
            + struct.pack("<H", 1)
            + struct.pack("<HHII", 0x0112, 3, 1, orientation)
            + struct.pack("<I", 0)
        )
        app1 = b"Exif\x00\x00" + tiff
        parts.append(b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1)
    sof = struct.pack(">BHHB", 8, h, w, 1) + b"\x01\x11\x00"
    parts.append(b"\xff\xc0" + struct.pack(">H", len(sof) + 2) + sof)
    parts.append(b"\xff\xd9")
    return b"".join(parts)


def _make_webp_vp8x(w, h):
    payload = b"\x00\x00\x00\x00" + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
    riff_body = b"WEBP" + b"VP8X" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(riff_body)) + riff_body


class TestCommandValidation(unittest.TestCase):
    def test_validate_command_slideshow_and_config(self):
        self.assertEqual(server.validate_command({"cmd": "slide_next"}), {"cmd": "slide_next"})
        self.assertEqual(server.validate_command({"cmd": "slide_prev"}), {"cmd": "slide_prev"})
        self.assertEqual(server.validate_command({"cmd": "slide_play"}), {"cmd": "slide_play"})
        self.assertEqual(server.validate_command({"cmd": "slide_pause"}), {"cmd": "slide_pause"})
        self.assertEqual(server.validate_command({"cmd": "slide_reload"}), {"cmd": "slide_reload"})
        self.assertEqual(server.validate_command({"cmd": "slide_goto", "index": -5}), {"cmd": "slide_goto", "index": 0})
        self.assertEqual(server.validate_command({"cmd": "slide_goto", "index": 3}), {"cmd": "slide_goto", "index": 3})
        self.assertEqual(
            server.validate_command({"cmd": "slide_interval", "seconds": 1}),
            {"cmd": "slide_interval", "seconds": 2.0},
        )
        self.assertEqual(
            server.validate_command({"cmd": "slide_interval", "seconds": 120}),
            {"cmd": "slide_interval", "seconds": 60.0},
        )

        long_name = "A" * 80 + "\n\x00"
        cfg_cmd = server.validate_command({
            "cmd": "config_set",
            "config": {
                "couple": long_name,
                "slideshow": {"intervalSec": 999, "shuffle": True},
                "scenes": {"drink": {"title": "DRINK!\x07", "unknownKey": "ignored"}},
                "unknownRoot": "ignored",
            },
        })
        self.assertEqual(cfg_cmd["cmd"], "config_set")
        self.assertEqual(cfg_cmd["config"]["couple"], "A" * 64)
        self.assertEqual(cfg_cmd["config"]["slideshow"]["intervalSec"], 60.0)
        self.assertTrue(cfg_cmd["config"]["slideshow"]["shuffle"])
        self.assertEqual(cfg_cmd["scenes"]["drink"]["title"] if "scenes" in cfg_cmd else cfg_cmd["config"]["scenes"]["drink"]["title"], "DRINK!")
        self.assertNotIn("unknownKey", cfg_cmd["config"]["scenes"]["drink"])
        self.assertNotIn("unknownRoot", cfg_cmd["config"])

    def test_validate_command_infinity_index_clamped(self):
        self.assertEqual(
            server.validate_command({"cmd": "slide_goto", "index": float("inf")}),
            {"cmd": "slide_goto", "index": 0},
        )
        self.assertEqual(
            server.validate_command({"cmd": "slide_goto", "index": 1e500}),
            {"cmd": "slide_goto", "index": 0},
        )


class TestHubSlideshow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.photos_dir = os.path.join(self.tmp.name, "photos")
        os.makedirs(self.photos_dir)
        self.cfg_path = os.path.join(self.tmp.name, "config.json")
        with open(self.cfg_path, "w", encoding="utf-8") as fh:
            json.dump(server.default_config(), fh)

    def tearDown(self):
        self.tmp.cleanup()

    def test_hub_slideshow_navigation_empty_and_populated(self):
        hub = server.Hub(photos_dir=self.photos_dir, config_path=self.cfg_path)
        self.assertEqual(hub.list_photos(), [])
        self.assertEqual(hub.state["slideTotal"], 0)
        self.assertEqual(hub.state["slideIndex"], 0)
        hub.apply({"cmd": "slide_next"})
        hub.apply({"cmd": "slide_prev"})
        hub.apply({"cmd": "slide_goto", "index": 5})
        self.assertEqual(hub.state["slideIndex"], 0)

        for name in ("01.jpg", "02.png", "03.webp", "notes.txt"):
            with open(os.path.join(self.photos_dir, name), "wb") as fh:
                fh.write(b"fake")
        hub.apply({"cmd": "slide_reload"})
        self.assertEqual(hub.list_photos(), ["01.jpg", "02.png", "03.webp"])
        self.assertEqual(hub.state["slideTotal"], 3)
        self.assertEqual(hub.state["slideIndex"], 0)

        hub.apply({"cmd": "slide_next"})
        self.assertEqual(hub.state["slideIndex"], 1)
        hub.apply({"cmd": "slide_next"})
        self.assertEqual(hub.state["slideIndex"], 2)
        hub.apply({"cmd": "slide_next"})
        self.assertEqual(hub.state["slideIndex"], 0)
        hub.apply({"cmd": "slide_prev"})
        self.assertEqual(hub.state["slideIndex"], 2)

        hub.apply({"cmd": "slide_pause"})
        self.assertFalse(hub.state["slidePlaying"])
        hub.last_slide_at = time.monotonic() - 100
        self.assertFalse(hub.tick_slideshow())
        self.assertEqual(hub.state["slideIndex"], 2)

        hub.apply({"cmd": "slide_play"})
        hub.apply({"cmd": "slide_interval", "seconds": 2.0})
        hub.last_slide_at = time.monotonic() - 5.0
        self.assertTrue(hub.tick_slideshow())
        self.assertEqual(hub.state["slideIndex"], 0)

    def test_portrait_pairing_for_png_jpeg_exif_and_webp(self):
        files = {
            "01_land.png": _make_png(1920, 1080),
            "02_port.png": _make_png(1080, 1920),
            "03_land2.jpg": _make_jpeg_sof0(1600, 900),
            "04_exif_port.jpg": _make_jpeg_sof0(1600, 1200, orientation=6),
            "05_port_odd.webp": _make_webp_vp8x(900, 1400),
        }
        for name, raw in files.items():
            with open(os.path.join(self.photos_dir, name), "wb") as fh:
                fh.write(raw)

        hub = server.Hub(photos_dir=self.photos_dir, config_path=self.cfg_path)
        self.assertEqual(hub.list_slides(), [
            ["01_land.png"],
            ["02_port.png", "04_exif_port.jpg"],
            ["03_land2.jpg"],
            ["05_port_odd.webp"],
        ])
        self.assertEqual(hub.state["slideTotal"], 4)
        hub.apply({"cmd": "slide_next"})
        self.assertEqual(hub.state["slideIndex"], 1)
        self.assertEqual(hub.state["slidePhotos"], ["02_port.png", "04_exif_port.jpg"])


class TestHTTPServerIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.photos_dir = os.path.join(self.tmp.name, "photos")
        os.makedirs(self.photos_dir)
        with open(os.path.join(self.photos_dir, "01.jpg"), "wb") as fh:
            fh.write(b"\xff\xd8\xff\xe0TESTJPG")
        with open(os.path.join(self.photos_dir, "bad.txt"), "wb") as fh:
            fh.write(b"nope")
        self.cfg_path = os.path.join(self.tmp.name, "config.json")
        with open(self.cfg_path, "w", encoding="utf-8") as fh:
            json.dump(server.default_config(), fh)

        self.orig_hub = server.HUB
        self.orig_token = server.TOKEN
        server.HUB = server.Hub(photos_dir=self.photos_dir, config_path=self.cfg_path)
        server.TOKEN = None
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        server.HUB = self.orig_hub
        server.TOKEN = self.orig_token
        self.tmp.cleanup()

    def _req(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        hdrs = dict(headers or {})
        raw = None
        if body is not None:
            raw = body if isinstance(body, (bytes, bytearray)) else json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=raw, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, dict(resp.getheaders()), data

    def test_photos_listing_and_traversal_blocked(self):
        status, _, data = self._req("GET", "/photos")
        self.assertEqual(status, 200)
        payload = json.loads(data.decode("utf-8"))
        self.assertEqual(payload["photos"], ["01.jpg"])

        status, hdrs, data = self._req("GET", "/photos/01.jpg")
        self.assertEqual(status, 200)
        self.assertEqual(hdrs.get("Content-Type"), "image/jpeg")
        self.assertEqual(data, b"\xff\xd8\xff\xe0TESTJPG")

        for bad in ("/photos/../server.py", "/photos/bad.txt", "/photos/sub/01.jpg"):
            s, _, _ = self._req("GET", bad)
            self.assertIn(s, (403, 404), msg=bad)

    def test_config_persistence_and_cmd_guards(self):
        status, _, data = self._req("GET", "/config")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data.decode("utf-8"))["couple"], "Alex & Jordan")

        # Missing X-Drinkcam header rejected
        status, _, _ = self._req("POST", "/cmd", {"cmd": "config_set", "config": {"couple": "X"}})
        self.assertEqual(status, 403)

        # Oversized body rejected
        status, _, _ = self._req("POST", "/cmd", b"{" + b"a" * 17000 + b"}", {"X-Drinkcam": "1"})
        self.assertEqual(status, 413)

        # Valid config_set persists to disk
        status, _, data = self._req(
            "POST",
            "/cmd",
            {"cmd": "config_set", "config": {"couple": "Sam & Taylor"}},
            {"X-Drinkcam": "1"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data.decode("utf-8"))["config"]["couple"], "Sam & Taylor")
        with open(self.cfg_path, "r", encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["couple"], "Sam & Taylor")

    def test_healthz_counts_slideshows(self):
        status, _, data = self._req("GET", "/healthz")
        self.assertEqual(status, 200)
        body = json.loads(data.decode("utf-8"))
        self.assertEqual(body, {"ok": True, "overlays": 0, "slideshows": 0, "controls": 0})

    def test_non_loopback_auth_required(self):
        class FakeLanHandler(server.Handler):
            def _peer_is_loopback(self):
                return False

        server.TOKEN = "secret-token-123"
        lan_httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), FakeLanHandler)
        lan_port = lan_httpd.server_address[1]
        t = threading.Thread(target=lan_httpd.serve_forever, daemon=True)
        t.start()
        try:
            def req(method, path, body=None, headers=None):
                conn = http.client.HTTPConnection("127.0.0.1", lan_port, timeout=3)
                conn.request(method, path, body=body, headers=headers or {})
                r = conn.getresponse()
                d = r.read()
                h = dict(r.getheaders())
                conn.close()
                return r.status, h, d

            for p in ("/photos", "/photos/01.jpg", "/config", "/state", "/events"):
                s, _, _ = req("GET", p)
                self.assertEqual(s, 403, msg=p)

            s, _, _ = req("POST", "/cmd", b'{"cmd":"slide_next"}', {"X-Drinkcam": "1"})
            self.assertEqual(s, 403)

            s, hdrs, _ = req("GET", "/auth?t=secret-token-123")
            self.assertEqual(s, 302)
            cookie = hdrs.get("Set-Cookie", "").split(";", 1)[0]
            self.assertTrue(cookie.startswith("dc="))

            s, _, _ = req("GET", "/photos", headers={"Cookie": cookie})
            self.assertEqual(s, 200)
            s, _, _ = req("GET", "/photos/01.jpg", headers={"Cookie": cookie})
            self.assertEqual(s, 200)
            s, _, _ = req("GET", "/config", headers={"Cookie": cookie})
            self.assertEqual(s, 200)

            s, _, _ = req("GET", "/auth?t=%C3%A9")
            self.assertEqual(s, 403)
        finally:
            lan_httpd.shutdown()
            lan_httpd.server_close()


if __name__ == "__main__":
    unittest.main()

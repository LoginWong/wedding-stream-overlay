#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local control server for the wedding stream overlays and photo slideshow.

One browser source in OBS renders all three cam effects (drink / kiss /
toast), and another renders the photo slideshow; this server fans show cues
out over Server-Sent Events and serves the operator console that issues them.

Standard library only - nothing to pip install. Target: Python 3.8+.

Usage
-----
  python server.py
      Binds 127.0.0.1:8787. Only processes on this machine can reach it, so no
      token is required. Use this when OBS and the control panel are both on
      the same PC.

  python server.py --lan
      Binds 0.0.0.0:8787 so a phone or tablet on the same network can open the
      control panel. A token is REQUIRED and is generated automatically if you
      do not supply one; the bootstrap URL is printed once at startup.

  python server.py --lan --host 192.168.1.50 --port 8787 --token <secret>

Security posture
----------------
* Default bind is loopback only. Binding any non-loopback address requires the
  explicit --lan flag; the server refuses otherwise (deny by default).
* Loopback peers are trusted (nothing off-box can reach them). Non-loopback
  peers must present a session cookie, obtained once via /auth?t=<token>.
  The token appears in a URL exactly once at bootstrap and is then stripped by
  a redirect; it is never written to disk and never appears in the access log.
* Access logging omits query strings entirely.
* State-changing requests (POST /cmd) additionally require a custom header,
  which forces a CORS preflight for cross-origin callers and blocks trivial
  CSRF form posts. No CORS response headers are ever sent.
* Static file, font, and photo serving are limited to explicit allowlists and
  strict filename patterns in their respective directories.
* Host header must be an IP literal or "localhost", which blocks DNS-rebinding
  attacks against this local service.
* Command payloads and dynamic text configs are validated against allowlists
  and clamped to range; overlays render text with textContent, never innerHTML.

Note on transport: LAN mode is plain HTTP, so control traffic is unencrypted
on the local network. That is an accepted trade-off for non-sensitive show-cue
data. Do not reuse this server for anything carrying PII or credentials.
"""

import argparse
import copy
import ipaddress
import json
import os
import queue
import random
import re
import secrets
import socket
import struct
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OVERLAY_FILE = "overlay.html"
SLIDESHOW_FILE = "slideshow.html"
CONTROL_FILE = "console.html"
STATIC_ALLOWLIST = (OVERLAY_FILE, SLIDESHOW_FILE, CONTROL_FILE)
FONTS_DIR = os.path.join(BASE_DIR, "fonts")
PHOTOS_DIR = os.path.join(BASE_DIR, "photos")
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")

# Font and photo filenames are matched against strict patterns instead of blind joins.
FONT_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,79}\.woff2$")
PHOTO_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,119}\.(?:jpg|jpeg|png|webp)$", re.IGNORECASE)
PHOTO_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
REDIRECT_ALLOWLIST = ("/" + OVERLAY_FILE, "/" + SLIDESHOW_FILE, "/" + CONTROL_FILE)

MAX_BODY_BYTES = 16384
MAX_SSE_CLIENTS = 16
HEARTBEAT_SEC = 15
LABEL_MAX_CHARS = 24
TEXT_MAX_CHARS = 64
DEFAULT_PORT = 8787
DEFAULT_SECONDS = 5.0
SLIDE_MIN_SEC = 2.0
SLIDE_MAX_SEC = 60.0
DEFAULT_SLIDE_SEC = 8.0

# The only overlay scenes the overlay page knows how to render.
SCENES = ("none", "drink", "kiss", "toast")
SCENE_TEXT_FIELDS = ("title", "iconL", "iconR", "slogan", "stripL", "stripLI", "stripR", "stripRI", "stamp", "clinkLabel")

DEFAULT_CONFIG = {
    "couple": "Alex & Jordan",
    "subtitle": "Wedding Celebration",
    "standby": {
        "eyebrow": "Welcome to the Wedding of",
        "footer": "精彩時刻 ‧ 即將連線",
    },
    "slideshow": {
        "intervalSec": DEFAULT_SLIDE_SEC,
        "showHeader": True,
        "showFooter": True,
        "footer": "幸福回憶 ‧ 精彩播放中",
        "shuffle": False,
        "pairPortraits": True,
    },
    "scenes": {
        "drink": {
            "title": "DRINK CAM!",
            "iconL": "⚡",
            "iconR": "⚡",
            "slogan": "🍺 乾 杯 吹 喇 叭 ‧ 飲 勝 🍺",
            "stripL": "一滴不留",
            "stripLI": "🍻",
            "stripR": "吹雞全清",
            "stripRI": "🚀",
            "stamp": "見 底 🍻",
            "clinkLabel": "CHEERS!",
        },
        "kiss": {
            "title": "KISS CAM!",
            "iconL": "💋",
            "iconR": "💖",
            "slogan": "✨ 甜 蜜 親 吻 ‧ 浪 漫 定 格 ✨",
            "stripL": "甜蜜一刻",
            "stripLI": "💕",
            "stripR": "幸福見證",
            "stripRI": "💐",
            "stamp": "KISS! 💋",
            "clinkLabel": "MWAH!",
        },
        "toast": {
            "title": "TOAST CAM!",
            "iconL": "🔥",
            "iconR": "🔥",
            "slogan": "⚡ BOTTOMS UP ‧ 飲 勝！乾 杯！⚡",
            "stripL": "全場齊飲",
            "stripLI": "🥂",
            "stripR": "一杯不留",
            "stripRI": "🍻",
            "stamp": "乾 杯 🎉",
            "clinkLabel": "CHEERS!",
        },
    },
}

TOKEN = None          # set in main() when running in --lan mode
SESSIONS = set()      # session ids issued to authenticated non-loopback peers
SESSION_LOCK = threading.Lock()


def default_config():
    """Return a fresh deep copy of the built-in display & slideshow config."""
    return copy.deepcopy(DEFAULT_CONFIG)


def _clean_text(value, max_chars=TEXT_MAX_CHARS, fallback=""):
    if not isinstance(value, str):
        return fallback
    text = "".join(ch for ch in value if ord(ch) >= 0x20 and ord(ch) != 0x7F)
    return text.strip()[:max_chars]


def _clamp_float(value, low, high, default):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return default
    if f != f:  # NaN
        return default
    return max(low, min(high, f))


def _clamp_int(value, low, high, default):
    try:
        if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
            return default
        i = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max(low, min(high, i))


def _clean_label(value):
    text = _clean_text(value, max_chars=LABEL_MAX_CHARS, fallback="")
    return text or "CHEERS!"


def _sanitize_config_patch(raw):
    """Validate and normalize a partial or full config update dict."""
    if not isinstance(raw, dict):
        raise ValueError("config must be a JSON object")
    patch = {}
    if "couple" in raw and isinstance(raw["couple"], str):
        patch["couple"] = _clean_text(raw["couple"], TEXT_MAX_CHARS)
    if "subtitle" in raw and isinstance(raw["subtitle"], str):
        patch["subtitle"] = _clean_text(raw["subtitle"], TEXT_MAX_CHARS)

    if isinstance(raw.get("standby"), dict):
        sb = {}
        for k in ("eyebrow", "footer"):
            if isinstance(raw["standby"].get(k), str):
                sb[k] = _clean_text(raw["standby"][k], TEXT_MAX_CHARS)
        if sb:
            patch["standby"] = sb

    if isinstance(raw.get("slideshow"), dict):
        ss_raw = raw["slideshow"]
        ss = {}
        if "intervalSec" in ss_raw:
            ss["intervalSec"] = _clamp_float(
                ss_raw["intervalSec"], SLIDE_MIN_SEC, SLIDE_MAX_SEC, DEFAULT_SLIDE_SEC
            )
        if "showHeader" in ss_raw:
            ss["showHeader"] = bool(ss_raw["showHeader"])
        if "showFooter" in ss_raw:
            ss["showFooter"] = bool(ss_raw["showFooter"])
        if "shuffle" in ss_raw:
            ss["shuffle"] = bool(ss_raw["shuffle"])
        if "pairPortraits" in ss_raw:
            ss["pairPortraits"] = bool(ss_raw["pairPortraits"])
        if isinstance(ss_raw.get("footer"), str):
            ss["footer"] = _clean_text(ss_raw["footer"], TEXT_MAX_CHARS)
        if ss:
            patch["slideshow"] = ss

    if isinstance(raw.get("scenes"), dict):
        scenes_patch = {}
        for sname in ("drink", "kiss", "toast"):
            s_raw = raw["scenes"].get(sname)
            if not isinstance(s_raw, dict):
                continue
            sp = {}
            for field in SCENE_TEXT_FIELDS:
                if isinstance(s_raw.get(field), str):
                    max_len = LABEL_MAX_CHARS if field == "clinkLabel" else TEXT_MAX_CHARS
                    sp[field] = _clean_text(s_raw[field], max_len)
            if sp:
                scenes_patch[sname] = sp
        if scenes_patch:
            patch["scenes"] = scenes_patch

    return patch


def _deep_merge_config(base, patch):
    out = copy.deepcopy(base)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge_config(out[k], v)
        else:
            out[k] = v
    return out


# --------------------------------------------------------------------------- #
# Pure-stdlib image dimension & orientation detection (PNG / JPEG / WebP)
# --------------------------------------------------------------------------- #
_JPEG_SOF_MARKERS = frozenset((
    0xC0, 0xC1, 0xC2, 0xC3,
    0xC5, 0xC6, 0xC7,
    0xC9, 0xCA, 0xCB,
    0xCD, 0xCE, 0xCF,
))


def _exif_orientation(app1_data):
    """Extract EXIF Orientation (1..8) from an APP1 payload, or None."""
    if not app1_data.startswith(b"Exif\x00\x00") or len(app1_data) < 14:
        return None
    tiff = app1_data[6:]
    if tiff[:4] == b"II*\x00":
        endian = "<"
    elif tiff[:4] == b"MM\x00*":
        endian = ">"
    else:
        return None
    try:
        ifd_off = struct.unpack(endian + "I", tiff[4:8])[0]
        if ifd_off + 2 > len(tiff):
            return None
        count = struct.unpack(endian + "H", tiff[ifd_off:ifd_off + 2])[0]
        pos = ifd_off + 2
        for _ in range(min(count, 128)):
            if pos + 12 > len(tiff):
                break
            tag, typ, cnt = struct.unpack(endian + "HHI", tiff[pos:pos + 8])
            if tag == 0x0112 and typ == 3 and cnt >= 1:
                return struct.unpack(endian + "H", tiff[pos + 8:pos + 10])[0]
            pos += 12
    except struct.error:
        return None
    return None


def _read_image_size(path):
    """Return (width, height) accounting for JPEG EXIF orientation, or None."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(32)
            if len(head) < 12:
                return None

            # PNG
            if head.startswith(b"\x89PNG\r\n\x1a\n") and len(head) >= 24 and head[12:16] == b"IHDR":
                w, h = struct.unpack(">II", head[16:24])
                return (w, h)

            # WebP
            if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
                chunk = head[12:16]
                if chunk == b"VP8X" and len(head) >= 30:
                    w = int.from_bytes(head[24:27], "little") + 1
                    h = int.from_bytes(head[27:30], "little") + 1
                    return (w, h)
                if chunk == b"VP8L" and len(head) >= 25 and head[20] == 0x2F:
                    b0, b1, b2, b3 = head[21:25]
                    w = (b0 | ((b1 & 0x3F) << 8)) + 1
                    h = ((b1 >> 6) | (b2 << 2) | ((b3 & 0x0F) << 10)) + 1
                    return (w, h)
                if chunk == b"VP8 " and len(head) >= 30 and head[23:26] == b"\x9d\x01\x2a":
                    raw_w, raw_h = struct.unpack("<HH", head[26:30])
                    return (raw_w & 0x3FFF, raw_h & 0x3FFF)
                return None

            # JPEG
            if head[:2] == b"\xff\xd8":
                fh.seek(2)
                orientation = None
                while True:
                    b = fh.read(1)
                    if not b:
                        break
                    if b != b"\xff":
                        continue
                    marker_b = fh.read(1)
                    while marker_b == b"\xff":
                        marker_b = fh.read(1)
                    if not marker_b:
                        break
                    m = marker_b[0]
                    if m in (0xD8, 0xD9, 0x00, 0x01) or (0xD0 <= m <= 0xD7):
                        if m == 0xD9:
                            break
                        continue
                    seg_len_b = fh.read(2)
                    if len(seg_len_b) < 2:
                        break
                    seg_len = struct.unpack(">H", seg_len_b)[0]
                    if seg_len < 2:
                        break
                    if m == 0xE1:
                        data = fh.read(min(seg_len - 2, 65536))
                        if len(seg_len_b) == 2 and seg_len - 2 > len(data):
                            fh.seek(seg_len - 2 - len(data), os.SEEK_CUR)
                        if orientation is None:
                            orientation = _exif_orientation(data)
                    elif m in _JPEG_SOF_MARKERS:
                        sof = fh.read(5)
                        if len(sof) < 5:
                            break
                        h, w = struct.unpack(">HH", sof[1:5])
                        if orientation in (5, 6, 7, 8):
                            return (h, w)
                        return (w, h)
                    elif m == 0xDA:  # Start of Scan
                        break
                    else:
                        fh.seek(seg_len - 2, os.SEEK_CUR)
    except OSError:
        return None
    return None


def _is_portrait_image(path):
    size = _read_image_size(path)
    if not size:
        return False
    w, h = size
    return h > w > 0


def _build_slides(photos, photos_dir, pair_portraits=True):
    """Group consecutive/available portrait photos into pairs; keep landscapes solo."""
    if not pair_portraits:
        return [[p] for p in photos]
    portrait_flags = [
        _is_portrait_image(os.path.join(photos_dir, p)) for p in photos
    ]
    used = set()
    slides = []
    for i, name in enumerate(photos):
        if i in used:
            continue
        used.add(i)
        if portrait_flags[i]:
            partner = None
            for j in range(i + 1, len(photos)):
                if j not in used and portrait_flags[j]:
                    partner = j
                    break
            if partner is not None:
                used.add(partner)
                slides.append([name, photos[partner]])
                continue
        slides.append([name])
    return slides


# --------------------------------------------------------------------------- #
# Pub/sub hub
# --------------------------------------------------------------------------- #
class Hub(object):
    """Fan-out of show cues, dynamic config, and slideshow state over SSE."""

    def __init__(self, photos_dir=PHOTOS_DIR, config_path=CONFIG_FILE):
        self._lock = threading.Lock()
        self._clients = {}        # client id -> (role, Queue)
        self._next_id = 1
        self.photos_dir = photos_dir
        self.config_path = config_path
        self.config = self._load_config()
        self.photos = []
        self.slides = []
        self.last_slide_at = time.monotonic()
        self.state = {
            "scene": "none",      # none | drink | kiss | toast
            "visible": True,      # master fade of the whole overlay page
            "phase": "idle",      # idle | running | done | manual
            "pct": 100.0,         # drink: beer remaining / toast: charge level
            "seconds": DEFAULT_SECONDS,
            "slideIndex": 0,
            "slideTotal": 0,
            "slidePlaying": True,
            "slideInterval": float(self.config["slideshow"]["intervalSec"]),
            "slidePhoto": "",
            "slidePhotos": [],
        }
        self.refresh_photos()

    def _load_config(self):
        cfg = default_config()
        if self.config_path and os.path.isfile(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                patch = _sanitize_config_patch(raw)
                cfg = _deep_merge_config(cfg, patch)
            except (OSError, ValueError):
                pass
        return cfg

    def _save_config(self):
        if not self.config_path:
            return
        parent = os.path.dirname(os.path.abspath(self.config_path))
        os.makedirs(parent, exist_ok=True)
        tmp = self.config_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.config, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, self.config_path)

    def _scan_photos(self):
        if not self.photos_dir or not os.path.isdir(self.photos_dir):
            return []
        try:
            entries = os.listdir(self.photos_dir)
        except OSError:
            return []
        valid = [
            name for name in entries
            if PHOTO_NAME_RE.match(name)
            and os.path.isfile(os.path.join(self.photos_dir, name))
        ]
        valid.sort(key=lambda s: s.lower())
        if self.config.get("slideshow", {}).get("shuffle"):
            random.shuffle(valid)
        return valid

    def list_photos(self):
        with self._lock:
            return list(self.photos)

    def list_slides(self):
        with self._lock:
            return [list(g) for g in self.slides]

    def _set_active_slide(self, idx):
        group = self.slides[idx]
        self.state["slideIndex"] = idx
        self.state["slidePhotos"] = list(group)
        self.state["slidePhoto"] = " + ".join(group)

    def refresh_photos(self):
        scanned = self._scan_photos()
        pair = bool(self.config.get("slideshow", {}).get("pairPortraits", True))
        grouped = _build_slides(scanned, self.photos_dir, pair_portraits=pair)
        with self._lock:
            current_group = list(self.state.get("slidePhotos") or [])
            self.photos = scanned
            self.slides = grouped
            total = len(grouped)
            self.state["slideTotal"] = total
            if total == 0:
                self.state["slideIndex"] = 0
                self.state["slidePhotos"] = []
                self.state["slidePhoto"] = ""
            else:
                if current_group in grouped:
                    idx = grouped.index(current_group)
                else:
                    idx = min(self.state["slideIndex"], total - 1)
                self._set_active_slide(idx)
            self.last_slide_at = time.monotonic()

    def _step_slide(self, delta):
        with self._lock:
            total = len(self.slides)
            if total == 0:
                self.state["slideIndex"] = 0
                self.state["slidePhotos"] = []
                self.state["slidePhoto"] = ""
                return
            idx = (self.state["slideIndex"] + delta) % total
            self._set_active_slide(idx)
            self.last_slide_at = time.monotonic()

    def _goto_slide(self, idx):
        with self._lock:
            total = len(self.slides)
            if total == 0:
                self.state["slideIndex"] = 0
                self.state["slidePhotos"] = []
                self.state["slidePhoto"] = ""
                return
            clamped = max(0, min(total - 1, idx))
            self._set_active_slide(clamped)
            self.last_slide_at = time.monotonic()

    def tick_slideshow(self):
        """Advance the slideshow if playing and the interval has elapsed."""
        advanced = False
        with self._lock:
            total = len(self.slides)
            if total > 0 and self.state["slidePlaying"]:
                now = time.monotonic()
                if (now - self.last_slide_at) >= self.state["slideInterval"]:
                    idx = (self.state["slideIndex"] + 1) % total
                    self._set_active_slide(idx)
                    self.last_slide_at = now
                    advanced = True
        if advanced:
            self.broadcast_state()
        return advanced

    def update_config(self, patch):
        with self._lock:
            prev_shuffle = self.config["slideshow"]["shuffle"]
            prev_pair = self.config["slideshow"].get("pairPortraits", True)
            self.config = _deep_merge_config(self.config, patch)
            self.state["slideInterval"] = float(self.config["slideshow"]["intervalSec"])
            new_shuffle = self.config["slideshow"]["shuffle"]
            new_pair = self.config["slideshow"].get("pairPortraits", True)
            self._save_config()
            cfg_copy = copy.deepcopy(self.config)
        if prev_shuffle != new_shuffle or prev_pair != new_pair:
            self.refresh_photos()
        return cfg_copy

    def subscribe(self, role):
        ch = queue.Queue(maxsize=64)
        with self._lock:
            if len(self._clients) >= MAX_SSE_CLIENTS:
                return None, None
            cid = self._next_id
            self._next_id += 1
            self._clients[cid] = (role, ch)
        self.broadcast_presence()
        return cid, ch

    def unsubscribe(self, cid):
        with self._lock:
            self._clients.pop(cid, None)
        self.broadcast_presence()

    def counts(self):
        with self._lock:
            overlays = sum(1 for role, _ in self._clients.values() if role == "overlay")
            slideshows = sum(1 for role, _ in self._clients.values() if role == "slideshow")
            controls = sum(1 for role, _ in self._clients.values() if role == "control")
        return overlays, slideshows, controls

    def broadcast(self, obj):
        payload = json.dumps(obj, ensure_ascii=False)
        with self._lock:
            targets = list(self._clients.items())
        for cid, (_role, ch) in targets:
            try:
                ch.put_nowait(payload)
            except queue.Full:
                # A wedged client must never block the show; drop it.
                with self._lock:
                    self._clients.pop(cid, None)

    def broadcast_presence(self):
        overlays, slideshows, controls = self.counts()
        self.broadcast({
            "type": "presence",
            "overlays": overlays,
            "slideshows": slideshows,
            "controls": controls,
        })

    def broadcast_state(self):
        with self._lock:
            snap = dict(self.state)
        snap["type"] = "state"
        self.broadcast(snap)

    def broadcast_config(self):
        with self._lock:
            cfg = copy.deepcopy(self.config)
        self.broadcast({"type": "config", "config": cfg})

    def apply(self, cmd):
        """Update server-side state to match a cue, then fan the cue out."""
        c = cmd["cmd"]
        if c == "scene":
            self.state["scene"] = cmd["name"]
            self.state["phase"] = "idle"
            self.state["pct"] = 100.0
        elif c == "visible":
            self.state["visible"] = cmd["on"]
        elif c == "reset":
            self.state["phase"] = "idle"
            self.state["pct"] = 100.0
        elif c == "drink_start":
            self.state["phase"] = "running"
            self.state["seconds"] = cmd["seconds"]
            self.state["pct"] = 100.0
        elif c == "drink_set":
            self.state["phase"] = "manual"
            self.state["pct"] = cmd["pct"]
        elif c == "drink_finish":
            self.state["phase"] = "done"
            self.state["pct"] = 0.0
        elif c == "toast_charge":
            self.state["phase"] = "running"
            self.state["seconds"] = cmd["seconds"]
        elif c == "kiss_count":
            self.state["phase"] = "running"
            self.state["seconds"] = cmd["seconds"]
        elif c == "slide_next":
            self._step_slide(1)
        elif c == "slide_prev":
            self._step_slide(-1)
        elif c == "slide_goto":
            self._goto_slide(cmd["index"])
        elif c == "slide_play":
            self.state["slidePlaying"] = True
            self.last_slide_at = time.monotonic()
        elif c == "slide_pause":
            self.state["slidePlaying"] = False
        elif c == "slide_interval":
            self.state["slideInterval"] = cmd["seconds"]
            self.last_slide_at = time.monotonic()
            self.update_config({"slideshow": {"intervalSec": cmd["seconds"]}})
            self.broadcast_config()
        elif c == "slide_reload":
            self.refresh_photos()
        elif c == "config_set":
            self.update_config(cmd["config"])
            self.broadcast_config()

        out = dict(cmd)
        out["type"] = "cmd"
        self.broadcast(out)
        self.broadcast_state()


HUB = Hub()


# --------------------------------------------------------------------------- #
# Command validation (allowlist + clamping)
# --------------------------------------------------------------------------- #
def validate_command(raw):
    """Return a normalised cue dict, or raise ValueError."""
    if not isinstance(raw, dict):
        raise ValueError("body must be a JSON object")
    name = raw.get("cmd")

    # --- global ---------------------------------------------------------
    if name == "scene":
        scene = raw.get("name")
        if scene not in SCENES:
            raise ValueError("unknown scene")
        return {"cmd": "scene", "name": scene}
    if name == "visible":
        return {"cmd": "visible", "on": bool(raw.get("on", True))}
    if name == "reset":
        return {"cmd": "reset"}

    # --- drink cam ------------------------------------------------------
    if name == "drink_start":
        return {"cmd": "drink_start",
                "seconds": _clamp_float(raw.get("seconds"), 1.0, 60.0, DEFAULT_SECONDS)}
    if name == "drink_set":
        return {"cmd": "drink_set", "pct": _clamp_float(raw.get("pct"), 0.0, 100.0, 100.0)}
    if name == "drink_finish":
        return {"cmd": "drink_finish"}

    # --- kiss cam -------------------------------------------------------
    if name == "kiss_burst":
        return {"cmd": "kiss_burst"}
    if name == "kiss_count":
        return {"cmd": "kiss_count",
                "seconds": _clamp_float(raw.get("seconds"), 1.0, 15.0, 3.0)}

    # --- toast cam ------------------------------------------------------
    if name == "toast_charge":
        return {"cmd": "toast_charge",
                "seconds": _clamp_float(raw.get("seconds"), 1.0, 30.0, 3.0)}
    if name == "toast_pop":
        return {"cmd": "toast_pop"}

    # --- shared one-shot ------------------------------------------------
    if name == "clink":
        return {"cmd": "clink", "label": _clean_label(raw.get("label"))}

    # --- slideshow ------------------------------------------------------
    if name in ("slide_next", "slide_prev", "slide_play", "slide_pause", "slide_reload"):
        return {"cmd": name}
    if name == "slide_goto":
        return {"cmd": "slide_goto", "index": _clamp_int(raw.get("index"), 0, 10000, 0)}
    if name == "slide_interval":
        return {"cmd": "slide_interval",
                "seconds": _clamp_float(raw.get("seconds"), SLIDE_MIN_SEC, SLIDE_MAX_SEC, DEFAULT_SLIDE_SEC)}

    # --- dynamic text & settings ----------------------------------------
    if name == "config_set":
        return {"cmd": "config_set", "config": _sanitize_config_patch(raw.get("config"))}

    raise ValueError("unknown cmd")


# --------------------------------------------------------------------------- #
# HTTP handler
# --------------------------------------------------------------------------- #
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "drinkcam"
    sys_version = ""

    # -- logging: never emit query strings (they carry the bootstrap token) --
    def log_message(self, fmt, *args):
        path = urlparse(self.path).path
        sys.stderr.write("%s  %s %s -> %s\n" % (
            time.strftime("%H:%M:%S"), self.command or "-", path, args[1] if len(args) > 1 else "-"))

    def log_error(self, fmt, *args):
        sys.stderr.write("%s  error on %s\n" % (time.strftime("%H:%M:%S"), urlparse(self.path).path))

    # -- helpers ---------------------------------------------------------- #
    def _peer_is_loopback(self):
        """True for the whole 127.0.0.0/8 range and ::1, not just 127.0.0.1."""
        peer = self.client_address[0]
        if peer.startswith("::ffff:"):
            peer = peer[7:]
        try:
            return ipaddress.ip_address(peer).is_loopback
        except ValueError:
            return False

    def _host_header_ok(self):
        """Reject DNS-rebinding: only IP literals and 'localhost' are allowed."""
        host = (self.headers.get("Host") or "").strip()
        if not host:
            return False
        if host.startswith("["):                      # [::1]:8787
            host = host[1:host.find("]")] if "]" in host else host[1:]
        elif host.count(":") == 1:
            host = host.split(":", 1)[0]
        if host.lower() == "localhost":
            return True
        try:
            ipaddress.ip_address(host)
            return True
        except ValueError:
            return False

    def _session_id(self):
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            name, _, value = part.strip().partition("=")
            if name == "dc":
                return value
        return None

    def _authorized(self):
        if self._peer_is_loopback():
            return True
        if TOKEN is None:
            return False
        sid = self._session_id()
        if not sid:
            return False
        with SESSION_LOCK:
            return sid in SESSIONS

    def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None,
              cache="no-store"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    # -- GET -------------------------------------------------------------- #
    def do_GET(self):
        if not self._host_header_ok():
            self._send(400, b"bad host")
            return
        parsed = urlparse(self.path)
        path, query = parsed.path, parse_qs(parsed.query)

        if path == "/auth":
            self._handle_auth(query)
            return
        if path in ("/", "/index.html"):
            self._send(302, b"", extra=[("Location", "/" + CONTROL_FILE)])
            return
        if path == "/healthz":
            overlays, slideshows, controls = HUB.counts()
            self._json(200, {
                "ok": True,
                "overlays": overlays,
                "slideshows": slideshows,
                "controls": controls,
            })
            return
        if path == "/state":
            if not self._authorized():
                self._send(403, b"forbidden")
                return
            self._json(200, HUB.state)
            return
        if path == "/config":
            if not self._authorized():
                self._send(403, b"forbidden")
                return
            self._json(200, HUB.config)
            return
        if path == "/photos":
            if not self._authorized():
                self._send(403, b"forbidden")
                return
            photos = HUB.list_photos()
            slides = HUB.list_slides()
            self._json(200, {
                "photos": photos,
                "slides": slides,
                "index": HUB.state["slideIndex"],
                "total": len(slides),
                "playing": HUB.state["slidePlaying"],
                "interval": HUB.state["slideInterval"],
            })
            return
        if path.startswith("/photos/"):
            self._handle_photo(path[len("/photos/"):])
            return
        if path == "/events":
            self._handle_events(query)
            return
        if path.startswith("/fonts/"):
            self._handle_font(path[len("/fonts/"):])
            return
        if path.lstrip("/") in STATIC_ALLOWLIST:
            self._handle_static(path.lstrip("/"))
            return
        self._send(404, b"not found")

    def _handle_auth(self, query):
        supplied = (query.get("t") or [""])[0]
        nxt = (query.get("next") or ["/" + CONTROL_FILE])[0]
        if nxt not in REDIRECT_ALLOWLIST:
            nxt = "/" + CONTROL_FILE
        if TOKEN is None:
            # Loopback-only mode: nothing to authenticate against.
            self._send(302, b"", extra=[("Location", nxt)])
            return
        if not secrets.compare_digest(supplied.encode("utf-8"), TOKEN.encode("utf-8")):
            self._send(403, b"forbidden")
            return
        sid = secrets.token_urlsafe(24)
        with SESSION_LOCK:
            SESSIONS.add(sid)
        cookie = "dc=%s; Path=/; HttpOnly; SameSite=Strict" % sid
        # Redirect strips the token from the URL so it never lands in history.
        self._send(302, b"", extra=[("Location", nxt), ("Set-Cookie", cookie)])

    def _handle_static(self, name):
        full = os.path.join(BASE_DIR, name)
        # Defence in depth: the name came from an allowlist, verify anyway.
        if os.path.dirname(os.path.abspath(full)) != BASE_DIR:
            self._send(403, b"forbidden")
            return
        try:
            with open(full, "rb") as fh:
                body = fh.read()
        except OSError:
            self._send(404, b"not found")
            return
        self._send(200, body, "text/html; charset=utf-8")

    def _handle_font(self, name):
        """Serve one bundled .woff2. Name must be a bare filename matching
        FONT_NAME_RE - no path separators, no traversal, no other extension."""
        if not FONT_NAME_RE.match(name):
            self._send(404, b"not found")
            return
        full = os.path.join(FONTS_DIR, name)
        if os.path.dirname(os.path.abspath(full)) != FONTS_DIR:
            self._send(403, b"forbidden")
            return
        try:
            with open(full, "rb") as fh:
                body = fh.read()
        except OSError:
            self._send(404, b"not found")
            return
        # Immutable: filenames carry the weight/subset, they never change content.
        self._send(200, body, "font/woff2", cache="public, max-age=604800, immutable")

    def _handle_photo(self, raw_name):
        """Serve one photo from HUB.photos_dir after strict filename & path checks."""
        if not self._authorized():
            self._send(403, b"forbidden")
            return
        name = unquote(raw_name)
        if not PHOTO_NAME_RE.match(name):
            self._send(404, b"not found")
            return
        photos_root = os.path.abspath(HUB.photos_dir)
        full = os.path.abspath(os.path.join(photos_root, name))
        if os.path.dirname(full) != photos_root:
            self._send(403, b"forbidden")
            return
        ext = os.path.splitext(name)[1].lower()
        mime = PHOTO_MIME.get(ext)
        if not mime:
            self._send(404, b"not found")
            return
        try:
            with open(full, "rb") as fh:
                body = fh.read()
        except OSError:
            self._send(404, b"not found")
            return
        self._send(200, body, mime, cache="no-cache")

    def _handle_events(self, query):
        if not self._authorized():
            self._send(403, b"forbidden")
            return
        req_role = (query.get("role") or [""])[0]
        role = req_role if req_role in ("overlay", "slideshow") else "control"
        cid, ch = HUB.subscribe(role)
        if cid is None:
            self._send(503, b"too many clients")
            return

        self.close_connection = True
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()

        try:
            overlays, slideshows, controls = HUB.counts()
            hello = dict(HUB.state)
            hello.update({
                "type": "hello",
                "role": role,
                "overlays": overlays,
                "slideshows": slideshows,
                "controls": controls,
                "config": copy.deepcopy(HUB.config),
            })
            self._write_sse("retry: 2000\n\n")
            self._write_sse("data: %s\n\n" % json.dumps(hello, ensure_ascii=False))
            while True:
                try:
                    payload = ch.get(timeout=HEARTBEAT_SEC)
                except queue.Empty:
                    self._write_sse(": ping\n\n")     # keeps idle connections alive
                    continue
                self._write_sse("data: %s\n\n" % payload)
        except (BrokenPipeError, ConnectionResetError, OSError, ValueError):
            pass
        finally:
            HUB.unsubscribe(cid)

    def _write_sse(self, text):
        self.wfile.write(text.encode("utf-8"))
        self.wfile.flush()

    # -- POST ------------------------------------------------------------- #
    def do_POST(self):
        if not self._host_header_ok():
            self._send(400, b"bad host")
            return
        if urlparse(self.path).path != "/cmd":
            self._send(404, b"not found")
            return
        if not self._authorized():
            self._send(403, b"forbidden")
            return
        # Custom header requirement: forces a CORS preflight for cross-origin
        # callers and blocks plain HTML form CSRF.
        if self.headers.get("X-Drinkcam") != "1":
            self._send(403, b"forbidden")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(400, b"bad length")
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            self._send(413, b"bad body size")
            return
        try:
            raw = json.loads(self.rfile.read(length).decode("utf-8"))
            cmd = validate_command(raw)
        except (ValueError, UnicodeDecodeError):
            self._json(400, {"ok": False, "error": "invalid command"})
            return
        HUB.apply(cmd)
        self._json(200, {"ok": True, "state": HUB.state, "config": HUB.config})


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def _slideshow_ticker_loop(stop_event):
    while not stop_event.wait(0.5):
        try:
            HUB.tick_slideshow()
        except Exception:
            pass


def local_ipv4_hint():
    """Best-effort LAN address for the printed bootstrap URL (no traffic sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))     # TEST-NET-1, never routed
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def main():
    global TOKEN
    ap = argparse.ArgumentParser(description="Wedding stream overlay & slideshow control server")
    ap.add_argument("--host", default=None, help="bind address (default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--lan", action="store_true",
                    help="explicitly allow a non-loopback bind so a phone can connect")
    ap.add_argument("--token", default=os.environ.get("DRINKCAM_TOKEN"),
                    help="shared secret for LAN control clients (default: auto-generated)")
    args = ap.parse_args()

    host = args.host if args.host else ("0.0.0.0" if args.lan else "127.0.0.1")

    try:
        is_loopback_bind = ipaddress.ip_address(host).is_loopback
    except ValueError:
        print("ERROR: --host must be an IP address, not a hostname.")
        return 2

    if not is_loopback_bind and not args.lan:
        print("ERROR: refusing to bind %s without --lan." % host)
        print("       Loopback-only is the default on purpose. Re-run with --lan")
        print("       if you really want other devices on the network to connect.")
        return 2

    if not is_loopback_bind:
        TOKEN = args.token or secrets.token_urlsafe(24)
    else:
        TOKEN = None

    stop_event = threading.Event()
    ticker = threading.Thread(target=_slideshow_ticker_loop, args=(stop_event,), daemon=True)
    ticker.start()

    httpd = ThreadingHTTPServer((host, args.port), Handler)
    httpd.daemon_threads = True

    print("=" * 68)
    print(" Wedding Stream Overlay & Slideshow control server")
    print("=" * 68)
    print(" bound to        : %s:%d" % (host, args.port))
    print(" OBS overlay src : http://127.0.0.1:%d/%s" % (args.port, OVERLAY_FILE))
    print(" OBS slideshow   : http://127.0.0.1:%d/%s  (%d photos)" % (
        args.port, SLIDESHOW_FILE, HUB.state["slideTotal"]))
    if TOKEN is None:
        print(" control panel   : http://127.0.0.1:%d/%s" % (args.port, CONTROL_FILE))
        print(" auth            : none (loopback only - nothing off-box can reach this)")
    else:
        ip = local_ipv4_hint() or host
        print(" control panel   : http://%s:%d/auth?t=%s" % (ip, args.port, TOKEN))
        print("                   ^ open this ONCE on the phone; the token is then")
        print("                     swapped for a session cookie and dropped from the URL.")
        print(" auth            : token required for non-loopback peers")
        print(" reminder        : LAN traffic is plain HTTP. Prefer your own hotspot")
        print("                   over venue Wi-Fi, and stop the server after the event.")
    print("-" * 68)
    print(" Ctrl+C to stop")
    print("=" * 68)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping")
    finally:
        stop_event.set()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

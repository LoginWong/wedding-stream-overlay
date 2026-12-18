# Wedding Stream Overlay & Photo Slideshow

[English](README.md) | [繁體中文](README.zh-TW.md)

A zero-dependency, 100% offline-ready livestream overlay, photo slideshow, and remote-control system built for **OBS Studio** wedding broadcasts.

- **Single Unified OBS Overlay (`overlay.html`)**: Switch cleanly between **Drink Cam**, **Kiss Cam**, and **Toast Cam** in one Browser Source with animated countdowns, clash/clink effects, and Canvas particle bursts.
- **Smart Photo Slideshow (`slideshow.html`)**: Auto-scans `drinkcam_server/photos/` (7 sample portrait & landscape wedding demo photos included out of the box), automatically pairs vertical portrait photos side-by-side at full screen height (`1080px`) with blurred ambient edges and Ken Burns motion, and hides stream clutter.
- **Dynamic Text Customization (`config.json` + live editor)**: Edit couple names, subtitles, scene titles, slogans, vertical strips, stamps, and standby/slideshow captions live from `console.html` without editing HTML or restarting OBS.
- **Desktop or Phone Remote Control (`console.html`)**: Powered by Server-Sent Events (SSE). Run locally on the OBS PC or over LAN/hotspot from a phone with token-authenticated session cookies.
- **100% Offline Fonts**: `Cinzel`, `Montserrat`, `Great Vibes`, and `Noto Serif TC` (`.woff2`) are bundled locally in `drinkcam_server/fonts/` — renders identically even with venue internet down.

---

## Preview Screenshots

### Photo Slideshow (Auto Portrait Pairing at Full 1080p Height)
![Photo Slideshow Portrait Pair](docs/screenshots/slideshow-portrait-pair.jpg)

### Unified Cam Overlays (`overlay.html` — transparent background over your OBS camera feed)
| Drink Cam | Kiss Cam |
|---|---|
| ![Drink Cam Overlay](docs/screenshots/overlay-drink-cam.png) | ![Kiss Cam Overlay](docs/screenshots/overlay-kiss-cam.png) |

### Operator Console (`console.html` — Desktop & Mobile Touch UI)
<img src="docs/screenshots/console-ui.png" alt="Operator Console UI" width="380">

---

## Project Structure

```text
wedding-stream-overlay/
├── README.md                         # English documentation
├── README.zh-TW.md                   # Traditional Chinese documentation (繁體中文說明)
├── LICENSE
├── drink_cam_overlay_v3.html         # Standalone file:// fallback for Drink Cam (no server needed)
├── standby.html                      # Standalone file:// standby screen
├── obs/
│   ├── Wedding_Stream_Scene.json     # Sanitized OBS Scene Collection template
│   ├── Wedding_Stream_Profile.ini    # Sanitized 1920x1080 OBS Profile template
│   └── mediamtx.example.yml          # Optional MediaMTX SRT relay config for mobile cameras
├── docs/
│   ├── srt-relay-guide.md            # Optional iPhone SRT -> Cloud Relay -> OBS guide (EN)
│   └── srt-relay-guide.zh-TW.md      # Optional iPhone SRT -> Cloud Relay -> OBS guide (繁體中文)
└── drinkcam_server/
    ├── server.py                     # Python 3.8+ stdlib HTTP + SSE control server
    ├── config.json                   # Editable dynamic text & slideshow defaults
    ├── overlay.html                  # OBS Browser Source: Drink / Kiss / Toast overlays
    ├── slideshow.html                # OBS Browser Source: Auto-scanning Photo Slideshow
    ├── console.html                  # Operator console (PC or Phone)
    ├── photos/                       # Drop .jpg/.jpeg/.png/.webp photos here (7 demo photos included)
    ├── fonts/                        # Locally bundled OFL-1.1 .woff2 fonts + licenses
    ├── start_console_local.command   # macOS launcher (loopback 127.0.0.1)
    ├── start_console_lan.command     # macOS launcher (LAN mode for phone control)
    ├── start_console_local.bat       # Windows launcher (loopback 127.0.0.1)
    ├── start_console_lan.bat         # Windows launcher (LAN mode for phone control)
    └── _find_python.sh
```

---

## Requirements

- **Python 3.8 or newer** (standard library only — nothing to `pip install`).
- **OBS Studio 28 or newer** (built-in Browser Source).

---

## Quick Start

### 1. Start the Control Server

- **Same PC as OBS (Recommended):**
  - **macOS:** double-click `drinkcam_server/start_console_local.command` (or run `./start_console_local.command` in Terminal).
  - **Windows:** double-click `drinkcam_server/start_console_local.bat`.
  - Open `http://127.0.0.1:8787/console.html` in Chrome/Safari/Edge (macOS opens it automatically).

- **Control from a Phone / Tablet (`--lan` mode):**
  - **macOS:** run `drinkcam_server/start_console_lan.command`.
  - **Windows:** run `drinkcam_server/start_console_lan.bat`.
  - Allow incoming connections in the OS firewall prompt (Private networks on Windows).
  - Open the one-time bootstrap URL printed in the terminal (`http://<your-ip>:8787/auth?t=<token>`) on your phone. The token is swapped for an `HttpOnly` session cookie and stripped from the URL.
  - *Tip: Prefer your own mobile hotspot over public venue Wi-Fi.*

*(Override default port `8787` with `DRINKCAM_PORT=9000` before running any launcher.)*

---

## OBS Studio Setup Guide

### Option A: Set Up Manually in OBS (Recommended)

1. **Set Canvas & Output Resolution:**
   - Open **OBS Settings → Video**.
   - Set **Base (Canvas) Resolution** to `1920x1080` and **Output (Scaled) Resolution** to `1920x1080`, **FPS** `30`.

2. **Add the Unified Cam Overlay Browser Source (`Cam 1` & `Cam 2`):**
   - In your `Cam 1` scene, click **Sources → + → Browser** and name it `Overlay`.
   - Configure the properties:
     - **Local file:** **Unchecked**
     - **URL:** `http://127.0.0.1:8787/overlay.html`
     - **Width:** `1920`
     - **Height:** `1080`
     - **Shutdown source when not visible:** **Unchecked** *(must stay connected so cues arrive instantly)*
     - **Refresh browser when scene becomes active:** **Unchecked**
   - In `Cam 2` (and any other camera scenes), click **Sources → + → Browser → Add Existing → `Overlay`** so OBS shares a single browser instance across cameras. Switching cameras will never interrupt an active countdown or burst.
   - *(Optional Safety)* Assign an OBS hotkey to **Show / Hide `Overlay`** as a hardware kill switch.

3. **Add the Photo Slideshow Scene (`Slideshow`):**
   - Create a new scene named `Slideshow`.
   - Click **Sources → + → Browser** and name it `Slideshow Browser`.
   - Configure the properties:
     - **Local file:** **Unchecked**
     - **URL:** `http://127.0.0.1:8787/slideshow.html`
     - **Width:** `1920`
     - **Height:** `1080`
     - **Shutdown source when not visible:** **Unchecked** *(keeps slide index & live text synced with `console.html`)*
     - **Refresh browser when scene becomes active:** **Unchecked**

4. **Add the Standby Scene (`Wedding Standby`):**
   - Create a scene named `Wedding Standby`.
   - Add a **Browser** source with **Local file: Checked** pointing to `standby.html` (`1920x1080`), or simply switch to the `Slideshow` scene.

5. **Verify Connection in `console.html`:**
   - Open `http://127.0.0.1:8787/console.html`.
   - The top-right indicator should show `overlay ×1 · slide ×1` once OBS has loaded both Browser Sources.

### Option B: Import the Included OBS Templates

Sanitized templates are provided in `obs/`:
- **Profile:** `obs/Wedding_Stream_Profile.ini` (`1920x1080`, `30fps`, `x264 6000 kbps`). Replace `/path/to/Recordings` with your local recording folder.
- **Scene Collection:** `obs/Wedding_Stream_Scene.json` (contains `Slideshow`, `Wedding Standby`, `Cam 1`, `Cam 2`).
  - Import via **Scene Collection → Import** in OBS.
  - Update `Cam 1 Feed` / `Cam 2 Feed` SRT URLs (`YOUR_SRT_SERVER_IP`) to match your camera ingest server (or replace with local capture cards).
  - Update `Standby Browser` local file path (`/path/to/wedding-stream-overlay/standby.html`) to your local repo path.

### Optional: Wireless Multi-Camera iPhone SRT → Cloud Relay → OBS

If you want to stream from roaming iPhones (using apps like **VISP**, **Larix Broadcaster**, or **Moblin**) over 5G into `Cam 1 Feed` / `Cam 2 Feed` via a cloud **MediaMTX** relay (e.g. AWS EC2), see the dedicated setup guide: [docs/srt-relay-guide.md](docs/srt-relay-guide.md) and [`obs/mediamtx.example.yml`](obs/mediamtx.example.yml).

---

## Adding Your Own Photos to the Slideshow

1. Seven sample wedding demo images (`demo-01-*` through `demo-07-*`, mostly portrait photos plus one landscape venue shot) are included in `drinkcam_server/photos/` so you can test both side-by-side portrait pairing and landscape display immediately.
2. Delete the demo images and drop your own `.jpg`, `.jpeg`, `.png`, or `.webp` photos into `drinkcam_server/photos/` (user photos are gitignored by default).
3. Click **↻ RELOAD** in `console.html` (under **Photo slideshow**) — no server or OBS restart needed.
4. Portrait photos (including phone photos with EXIF rotation) are automatically paired two-up side-by-side at full `1080px` screen height; landscape photos and any odd leftover portrait fill the screen cleanly with a blurred, dimmed ambient backdrop.

---

## Customizing Text Dynamically

- **Live from Console (No restart needed):**
  - Open `console.html` and expand **Customize Text & Branding**.
  - Edit Couple Names, Subtitle, Slideshow Footer, Standby texts, or per-scene titles/slogans/side strips/stamps, then click **SAVE & APPLY LIVE**.
  - Changes persist to `drinkcam_server/config.json` and broadcast immediately over SSE to both `overlay.html` and `slideshow.html`.
- **Or edit `drinkcam_server/config.json` directly** before launching `server.py`.

---

## Keyboard Fallbacks (OBS Interact)

If the control server stops mid-event, right-click the Browser Source in OBS and choose **Interact**:

- **`overlay.html`:** `0` none · `1` drink · `2` kiss · `3` toast · `D` drink chug (5s) · `K` kiss countdown (3s) · `T` toast charge (3s) · `C` clink · `B` particle burst · `R` reset · `H` toggle master fade.
- **`slideshow.html` (offline fallback):** `Space` play/pause · `ArrowLeft` / `ArrowRight` previous/next photo · `R` reload `/photos`.
- **Standalone File Fallback:** If you need a server-free Drink Cam overlay, point the OBS Browser Source at `drink_cam_overlay_v3.html` (`Local file: Checked`, `Shutdown source when not visible: Checked`).

---

## Security Posture

- Loopback (`127.0.0.1`) is the default bind; non-loopback binding requires `--lan`.
- Non-loopback peers require a one-time `/auth?t=<token>` bootstrap exchange for an `HttpOnly; SameSite=Strict` session cookie; tokens are never logged or written to disk.
- `POST /cmd` enforces `X-Drinkcam: 1` (prevents plain-form CSRF), Host header checks (prevents DNS rebinding), and payload size/range limits.
- Static files, fonts, and photos are served via strict allowlists/regexes and canonical directory containment checks.
- All dynamic text is inserted with `textContent`, never `innerHTML`.

---

## Running Tests

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

---

## License & Copyright Statement

- **Code:** Licensed under the [MIT License](LICENSE).
- **No Copyrighted Third-Party Documents or Media:** This repository does not contain any proprietary documents, private files, or copyrighted third-party photographs. All sample images in `drinkcam_server/photos/` (`demo-01-*` through `demo-07-*`) are AI-generated synthetic placeholders for demonstration only.
- **Bundled Fonts:** The `.woff2` font files in `drinkcam_server/fonts/` are unmodified open-source distributions licensed under **SIL OFL-1.1** (see `drinkcam_server/fonts/LICENSE-*.txt` and `drinkcam_server/fonts/SOURCES.txt`).

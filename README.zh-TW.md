# Wedding Stream Overlay & Photo Slideshow（婚禮直播互動圖層與相片輪播系統）

[English](README.md) | [繁體中文](README.zh-TW.md)

這是一套專為 **OBS Studio** 婚禮直播現場設計的零外部依賴、可完全離線運作的互動覆蓋層、相片輪播與多裝置遙控系統：

- **三合一互動圖層（`overlay.html`）**：只需在 OBS 新增單一個瀏覽器來源，即可即時切換 **Drink Cam（飲勝）**、**Kiss Cam（親吻）**、**Toast Cam（敬酒）**，內建倒數計時、乾杯碰杯動畫與 Canvas 粒子特效。
- **智慧相片輪播（`slideshow.html`）**：自動掃描 `drinkcam_server/photos/`（內附 7 張人像與場地 Demo 相片），支援讀取手機直拍 EXIF 旋轉資訊，自動將**兩張直向相片滿高（`1080px`）並排顯示**，橫向相片則以模糊光影底圖＋Ken Burns 慢速推拉呈現，直播畫面不留多餘資訊標籤。
- **動態文字設定（`config.json` ＋ 即時編輯）**：不需修改任何 HTML 程式碼，直接在操作台 `console.html` 即可即時修改新人名字、副標、各場景標題／Slogan／左右直排字條／印章文字與待機／輪播標語，套用後立刻同步至 OBS 畫面。
- **電腦／手機雙用控制台（`console.html`）**：透過 Server-Sent Events（SSE）即時推播，可於直播本機操作，也可啟用 `--lan` 模式讓現場工作人員用手機遙控。
- **100% 離線字型**：已內建打包 `Cinzel`、`Montserrat`、`Great Vibes`、`Noto Serif TC`（`.woff2`）於 `drinkcam_server/fonts/`，婚禮現場即使斷網也能確保中英文字體正常渲染。

---

## 畫面展示範例

### 相片輪播（雙直照自動滿高並排）
![Photo Slideshow Portrait Pair](docs/screenshots/slideshow-portrait-pair.jpg)

### 三合一互動圖層（`overlay.html` — 透明背景，實際播映時會疊加在攝影機畫面上）
| Drink Cam（飲勝） | Kiss Cam（親吻） |
|---|---|
| ![Drink Cam Overlay](docs/screenshots/overlay-drink-cam.png) | ![Kiss Cam Overlay](docs/screenshots/overlay-kiss-cam.png) |

### 操作控制台（`console.html` — 支援電腦與手機觸控操作）
<img src="docs/screenshots/console-ui.png" alt="Operator Console UI" width="380">

---

## 專案目錄結構

```text
wedding-stream-overlay/
├── README.md                         # 英文說明文件
├── README.zh-TW.md                   # 繁體中文說明文件
├── LICENSE
├── drink_cam_overlay_v3.html         # 單機免伺服器備援 Drink Cam 圖層（file://）
├── standby.html                      # 單機待機畫面（file://）
├── obs/
│   ├── Wedding_Stream_Scene.json     # 去個人化的 OBS 場景集範本
│   ├── Wedding_Stream_Profile.ini    # 去個人化的 1920x1080 OBS 設定檔範本
│   └── mediamtx.example.yml          # 選用的 MediaMTX SRT 中繼範例設定
├── docs/
│   ├── srt-relay-guide.md            # 選用的手機 SRT → 雲端中繼 → OBS 指南（英文）
│   └── srt-relay-guide.zh-TW.md      # 選用的手機 SRT → 雲端中繼 → OBS 指南（繁體中文）
└── drinkcam_server/
    ├── server.py                     # Python 3.8+ 純標準函式庫 HTTP + SSE 控制伺服器
    ├── config.json                   # 動態文字與輪播預設設定檔
    ├── overlay.html                  # OBS 來源：Drink / Kiss / Toast 互動圖層
    ├── slideshow.html                # OBS 來源：自動掃描相片輪播頁
    ├── console.html                  # 操作控制台（電腦 / 手機適用）
    ├── photos/                       # 放入 .jpg/.jpeg/.png/.webp 相片（內附 7 張 Demo 圖）
    ├── fonts/                        # 本地打包 OFL-1.1 .woff2 字型與授權檔
    ├── start_console_local.command   # macOS 啟動腳本（僅限本機 127.0.0.1）
    ├── start_console_lan.command     # macOS 啟動腳本（LAN 模式，供手機遙控）
    ├── start_console_local.bat       # Windows 啟動腳本（僅限本機 127.0.0.1）
    ├── start_console_lan.bat         # Windows 啟動腳本（LAN 模式，供手機遙控）
    └── _find_python.sh
```

---

## 系統需求

- **Python 3.8 或以上**（完全使用標準函式庫，**不需要** `pip install` 任何套件）。
- **OBS Studio 28 或以上**（內建 Browser Source）。

---

## 快速啟動

### 1. 啟動控制伺服器

- **單機模式（OBS 與控制台同一台電腦，最推薦）：**
  - **macOS：** 雙擊 `drinkcam_server/start_console_local.command`（或在終端機執行 `./start_console_local.command`）。
  - **Windows：** 雙擊 `drinkcam_server/start_console_local.bat`。
  - 啟動後用瀏覽器開啟 `http://127.0.0.1:8787/console.html`（macOS 會自動開啟）。

- **手機／平板遙控模式（`--lan`）：**
  - **macOS：** 執行 `drinkcam_server/start_console_lan.command`。
  - **Windows：** 執行 `drinkcam_server/start_console_lan.bat`。
  - 若系統跳出防火牆提示，請允許連線（Windows 建議僅勾選「私人網路」）。
  - 用手機開啟終端機印出的一次性登入網址 `http://<你的區域IP>:8787/auth?t=<token>`；系統會自動換發 `HttpOnly` Session Cookie 並將 Token 從網址移除。
  - *現場建議：優先使用手機個人熱點，避免使用不穩定或互通性受限的場地公用 Wi-Fi。*

*(若 `8787` 埠已被佔用，可在啟動前設定環境變數 `DRINKCAM_PORT=9000`。)*

---

## OBS Studio 詳細設定步驟

### 方法 A：手動設定（推薦，最穩定）

1. **設定畫布與輸出解析度：**
   - 打開 **OBS 設定 → 視訊（Video）**。
   - 將 **基礎（畫布）解析度** 與 **輸出（縮放）解析度** 皆設為 `1920x1080`，**FPS** 設為 `30`。

2. **加入互動圖層 Browser Source（`Cam 1` 與 `Cam 2` 共用）：**
   - 在 `Cam 1` 場景中，點選 **來源 → + → 瀏覽器（Browser）**，命名為 `Overlay`。
   - 設定參數：
     - **本機檔案（Local file）：** **取消勾選**
     - **URL：** `http://127.0.0.1:8787/overlay.html`
     - **寬度：** `1920`
     - **高度：** `1080`
     - **不可見時關閉來源（Shutdown source when not visible）：** **取消勾選** *（需保持常駐連線才能即時接收指令）*
     - **場景變為活動時重新整理瀏覽器（Refresh browser when scene becomes active）：** **取消勾選**
   - 切換到 `Cam 2`（或其他機位場景）時，點選 **來源 → + → 瀏覽器 → 新增現有來源 → 選擇 `Overlay`**。共用同一個實例可確保切換機位時不會中斷正在進行的倒數或粒子特效。
   - *（安全備援建議）* 可在 OBS 熱鍵設定中為 `Overlay` 綁定一組「顯示／隱藏」快速鍵，作為緊急一鍵關閉開關。

3. **新增相片輪播場景（`Slideshow`）：**
   - 新增一個名為 `Slideshow` 的場景。
   - 點選 **來源 → + → 瀏覽器**，命名為 `Slideshow Browser`。
   - 設定參數：
     - **本機檔案：** **取消勾選**
     - **URL：** `http://127.0.0.1:8787/slideshow.html`
     - **寬度：** `1920`
     - **高度：** `1080`
     - **不可見時關閉來源：** **取消勾選** *（維持與 `console.html` 的頁數與動態文字同步）*
     - **場景變為活動時重新整理瀏覽器：** **取消勾選**

4. **新增待機場景（`Wedding Standby`）：**
   - 新增場景 `Wedding Standby`，加入一個指向 `standby.html`（勾選本機檔案、`1920x1080`）的瀏覽器來源，或直接於活動空檔切換至 `Slideshow` 場景。

5. **確認連線狀態：**
   - 打開 `http://127.0.0.1:8787/console.html`。
   - 右上角狀態顯示 `overlay ×1 · slide ×1` 即代表 OBS 已成功載入兩個來源。

### 方法 B：直接匯入專案內附的 OBS 範本

專案內 [obs/](obs/) 目錄已整理好去個人化的範本：
- **設定檔（Profile）：** `obs/Wedding_Stream_Profile.ini`（`1920x1080`、`30fps`、`x264 6000 kbps`）。匯入後請將錄影路徑 `/path/to/Recordings` 改為您的本機資料夾。
- **場景集（Scene Collection）：** `obs/Wedding_Stream_Scene.json`（內含 `Slideshow`、`Wedding Standby`、`Cam 1`、`Cam 2`）。
  - 於 OBS 點選 **場景集 → 匯入**。
  - 將 `Cam 1 Feed` / `Cam 2 Feed` 中的 SRT 位址（`YOUR_SRT_SERVER_IP`）改為您的串流接收伺服器，或替換為本機擷取卡／攝影機來源。
  - 將 `Standby Browser` 的本機路徑 `/path/to/wedding-stream-overlay/standby.html` 更新為您電腦上的實際路徑。

### 選用架構：手機 5G SRT（VISP 等）→ 雲端中繼 → OBS 多機位

如果您想使用現場遊走拍攝的 iPhone（搭配 **VISP**、**Larix Broadcaster** 或 **Moblin** 等 App）透過 5G 走 SRT 推流到雲端 **MediaMTX**（例如 AWS EC2）再拉回 OBS 的 `Cam 1 Feed` / `Cam 2 Feed`，請參閱：[docs/srt-relay-guide.zh-TW.md](docs/srt-relay-guide.zh-TW.md) 與範例設定 [`obs/mediamtx.example.yml`](obs/mediamtx.example.yml)。

---

## 放入自己的婚禮相片

1. `drinkcam_server/photos/` 已內附 7 張婚禮 Demo 相片（`demo-01-*` 至 `demo-07-*`，包含直向人物合照與橫向場地照），啟動後即可立即預覽雙直照並排與橫照效果。
2. 正式使用時，刪除 Demo 照片並把您的 `.jpg`、`.jpeg`、`.png` 或 `.webp` 放進 `drinkcam_server/photos/`（`.gitignore` 預設會忽略使用者新增的照片）。
3. 在 `console.html` 的 **Photo slideshow** 區塊按下 **↻ RELOAD** 即可立刻重新掃描，不需重開伺服器或 OBS。
4. 系統會自動識別直向與橫向相片（含手機直拍的 EXIF 方向資訊）：**兩張直照會自動滿高（`1080px`）並排顯示**，橫照與落單的直照則搭配柔和模糊光影底圖全螢幕顯示。

---

## 動態自訂畫面文字

- **直接於控制台即時修改（免重啟）：**
  - 打開 `console.html` 並展開 **Customize Text & Branding**。
  - 修改新人名字、副標、輪播頁尾、待機字樣，或切換 `DRINK` / `KISS` / `TOAST` 分頁修改標題、Slogan、左右直排字條、完成印章與乾杯標籤，按下 **SAVE & APPLY LIVE** 後會自動寫入 `drinkcam_server/config.json` 並即時推送至 OBS。
- **或於啟動前直接編輯 `drinkcam_server/config.json`**。

---

## 現場緊急鍵盤備援（OBS 互動模式）

若控制伺服器在活動中途意外關閉，可在 OBS 對該瀏覽器來源按右鍵選擇 **互動（Interact）** 直接使用鍵盤操作：

- **`overlay.html`：** `0` 隱藏 · `1` Drink · `2` Kiss · `3` Toast · `D` Drink 倒數 (5s) · `K` Kiss 倒數 (3s) · `T` Toast 蓄力 (3s) · `C` 碰杯 · `B` 粒子噴發 · `R` 重置 · `H` 總淡出切換。
- **`slideshow.html`（離線備援）：** `Space` 播放/暫停 · `←` / `→` 上一張／下一張 · `R` 重新讀取 `/photos`。
- **純單機備援檔：** 若需要完全不開 Python 伺服器的 Drink Cam，可改將 OBS 瀏覽器來源指向 `drink_cam_overlay_v3.html`（勾選本機檔案與「不可見時關閉來源」）。

---

## 安全性設計

- 預設僅綁定 `127.0.0.1` 本機迴路；必須明確加上 `--lan` 才會對外監聽區域網路。
- 非本機裝置須透過一次性 `/auth?t=<token>` 換取 `HttpOnly; SameSite=Strict` Cookie，Token 不寫入硬碟亦不記錄於存取日誌。
- `POST /cmd` 強制驗證 `X-Drinkcam: 1` 自訂標頭（阻擋表單 CSRF）、Host 標頭檢查（阻擋 DNS rebinding）與請求大小／數值上下限。
- 靜態頁面、字型與相片皆採用嚴格白名單與正則檢查，並驗證規範化路徑邊界。
- 所有動態文字皆透過 `textContent` 寫入 DOM，絕不使用 `innerHTML`。

---

## 執行自動化測試

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

---

## 授權條款與版權聲明

- **程式碼：** 採用 [MIT License](LICENSE) 開源授權（含無擔保與免責條款）。
- **無受版權保護之第三方文件或圖片素材聲明：** 本專案不包含任何受版權限制的第三方文件、私人資料或商業圖庫照片；`drinkcam_server/photos/` 內附的 Demo 相片（`demo-01-*` 至 `demo-07-*`）均為 AI 生成的虛構範例圖，僅供功能展示使用。
- **內建字型：** `drinkcam_server/fonts/` 內的 `.woff2` 字型檔均為未經修改的開源字型，依 **SIL OFL-1.1** 授權隨附（詳見 `drinkcam_server/fonts/LICENSE-*.txt` 與 `SOURCES.txt`）。

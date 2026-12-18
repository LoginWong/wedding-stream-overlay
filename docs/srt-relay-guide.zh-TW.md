# 選用指南：手機 SRT（VISP 等 App）→ 雲端中繼（AWS / MediaMTX）→ OBS 多機位架構

[English](srt-relay-guide.md) | [繁體中文](srt-relay-guide.zh-TW.md)

如果您希望婚禮現場使用多台 **iPhone 走 5G/LTE 無線遊走拍攝**（不必拉長長的 HDMI 線或帶多張擷取卡），可以透過 **SRT 協定** 將手機畫面推流到一台輕量雲端中繼伺服器（例如 AWS EC2 ＋ **MediaMTX**），再由現場筆電上的 OBS 拉回來混流與套用互動圖層。

> 此架構為**完全選用**。`drinkcam_server` 本身不綁定任何攝影機輸入方式（USB 擷取卡、Webcam、NDI、RTMP 或 SRT 皆可直接搭配使用）。

---

## 整體架構

```text
iPhone 機位 1（VISP / Larix / Moblin, 5G）──▶ srt://<SERVER_IP>:8890?streamid=publish:cam1 ──┐
                                                                                             ▼
                                                                              雲端中繼 (MediaMTX, UDP 8890)
                                                                                             │
iPhone 機位 2（VISP / Larix / Moblin, 5G）──▶ srt://<SERVER_IP>:8890?streamid=publish:cam2 ──┤
                                                                                             ▼
                                                                    OBS Studio（Cam 1 Feed / Cam 2 Feed）
                                                                    srt://<SERVER_IP>:8890?streamid=read:cam1&latency=100
```

---

## 步驟一：架設雲端 SRT 中繼（AWS EC2 / VPS）

1. 在距離婚禮場地最近的區域開一台小型 Linux 虛擬機（例如 AWS EC2 `t3.micro` / `t3.small` Ubuntu）。
2. 在 **安全群組（Security Group）** 的傳入規則開放 **UDP Port `8890`**（若有固定 IP 可限制來源，或於設定檔加上 SRT Passphrase）。
3. 使用本專案提供的 [`obs/mediamtx.example.yml`](../obs/mediamtx.example.yml) 啟動 **MediaMTX**：

```bash
docker run -d --name wedding-srt --restart unless-stopped \
  -p 8890:8890/udp \
  -v /path/to/mediamtx.example.yml:/mediamtx.yml \
  bluenviron/mediamtx:latest
```

*（亦可直接下載 MediaMTX 單一執行檔並執行 `./mediamtx mediamtx.example.yml`。）*

---

## 步驟二：設定手機推流 App（VISP / Larix / Moblin）

在各台擔任機位的 iPhone 上，打開支援 SRT 推流的 App（例如 **VISP**、**Larix Broadcaster** 或 **Moblin**），新增推流目標：

| 欄位 | 機位 1（Cam 1） | 機位 2（Cam 2） |
|---|---|---|
| 協定 | SRT（Caller 模式） | SRT（Caller 模式） |
| 主機 / 埠號 | `<你的中繼伺服器 IP>` : `8890` | `<你的中繼伺服器 IP>` : `8890` |
| Stream ID | `publish:cam1` | `publish:cam2` |
| Latency（延遲） | `150–250 ms` *（人多訊號差時可調高至 `300–500 ms`）* | `150–250 ms` |
| 影像建議 | `1920x1080`, `30 fps`, `4–6 Mbps` (H.264 / HEVC) | `1920x1080`, `30 fps`, `4–6 Mbps` |

---

## 步驟三：在 OBS Studio 拉回影像來源

專案內的 [`obs/Wedding_Stream_Scene.json`](../obs/Wedding_Stream_Scene.json) 範本已經預設好 `Cam 1 Feed` 與 `Cam 2 Feed` 兩個 **媒體來源（Media Source）**：

- **本機檔案：** 取消勾選
- **輸入（Input）：**
  - Cam 1：`srt://<你的中繼伺服器 IP>:8890?streamid=read:cam1&latency=100`
  - Cam 2：`srt://<你的中繼伺服器 IP>:8890?streamid=read:cam2&latency=100`
- **輸入格式（Input Format）：** `mpegts`
- **網路緩衝：** `0 MB`
- **重新連線延遲：** `1 秒`
- **來源變成活動狀態時重新開始播放：** **取消勾選** *（確保 `Cam 1` 與 `Cam 2` 切換時保持即時熱連線不黑屏）*

---

## 安全與活動後清理提醒

- **加上推流密碼：** 正式活動建議在 `obs/mediamtx.example.yml` 取消註解 `srtPublishPassphrase` 與 `srtReadPassphrase`，並在 SRT 網址加上 `&passphrase=...`，避免陌生人掃描到埠號誤推或偷看畫面。
- **切勿上傳金鑰與 IP：** 請勿將真實的伺服器 IP、`.pem` 私鑰或密碼提交進 Git 倉庫。
- **婚禮結束後關機：** 活動結束後記得關閉或刪除雲端主機，避免產生額外費用。

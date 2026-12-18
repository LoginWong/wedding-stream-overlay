# Optional Guide: Multi-Camera iPhone SRT → Cloud Relay → OBS

[English](srt-relay-guide.md) | [繁體中文](srt-relay-guide.zh-TW.md)

If you want wireless roving camera angles at a wedding venue using **iPhones** (instead of HDMI capture cards), you can stream **SRT** over 5G/LTE from each phone to a lightweight cloud relay (such as an AWS EC2 / Lightsail instance running **MediaMTX**) and pull those feeds into OBS Studio.

> This workflow is **completely optional**. `drinkcam_server` works with any OBS camera source (webcams, capture cards, NDI, RTMP, or SRT).

---

## Architecture

```text
iPhone Cam 1 (VISP / Larix / Moblin, 5G) ──▶ srt://<SERVER_IP>:8890?streamid=publish:cam1 ──┐
                                                                                             ▼
                                                                              Cloud Relay (MediaMTX, UDP 8890)
                                                                                             │
iPhone Cam 2 (VISP / Larix / Moblin, 5G) ──▶ srt://<SERVER_IP>:8890?streamid=publish:cam2 ──┤
                                                                                             ▼
                                                                    OBS Studio (Cam 1 Feed / Cam 2 Feed)
                                                                    srt://<SERVER_IP>:8890?streamid=read:cam1&latency=100
```

---

## Step 1: Set Up the Cloud Relay (AWS EC2 / VPS)

1. Launch a small Linux VM (e.g. `t3.micro` / `t3.small` Ubuntu) in the region closest to your wedding venue.
2. In your **Security Group / Firewall**, allow **Inbound UDP port `8890`** (prefer restricting source IPs if possible, or use SRT passphrases in `mediamtx.yml`).
3. Start **MediaMTX** using [`obs/mediamtx.example.yml`](../obs/mediamtx.example.yml):

```bash
docker run -d --name wedding-srt --restart unless-stopped \
  -p 8890:8890/udp \
  -v /path/to/mediamtx.example.yml:/mediamtx.yml \
  bluenviron/mediamtx:latest
```

*(Or download the official MediaMTX binary and run `./mediamtx mediamtx.example.yml`.)*

---

## Step 2: Configure the iPhone Streaming App (VISP / Larix / Moblin)

On each roving iPhone, open an SRT-capable camera app (such as **VISP**, **Larix Broadcaster**, or **Moblin**) and create a connection:

| Setting | Cam 1 Value | Cam 2 Value |
|---|---|---|
| Protocol | SRT (Caller mode) | SRT (Caller mode) |
| Host / Port | `<YOUR_SERVER_IP>` : `8890` | `<YOUR_SERVER_IP>` : `8890` |
| Stream ID | `publish:cam1` | `publish:cam2` |
| Latency | `150–250 ms` *(use `300–500 ms` on crowded 5G)* | `150–250 ms` |
| Video | `1920x1080`, `30 fps`, `4–6 Mbps` (H.264/HEVC) | `1920x1080`, `30 fps`, `4–6 Mbps` |

---

## Step 3: Pull the Feeds into OBS Studio

Our [`obs/Wedding_Stream_Scene.json`](../obs/Wedding_Stream_Scene.json) template already pre-configures `Cam 1 Feed` and `Cam 2 Feed` as **Media Source** (`ffmpeg_source`) items:

- **Local File:** Unchecked
- **Input:**
  - Cam 1: `srt://<YOUR_SERVER_IP>:8890?streamid=read:cam1&latency=100`
  - Cam 2: `srt://<YOUR_SERVER_IP>:8890?streamid=read:cam2&latency=100`
- **Input Format:** `mpegts`
- **Network Buffering:** `0 MB`
- **Reconnect Delay:** `1 s`
- **Restart playback when source becomes active:** Unchecked *(keeps cuts between Cam 1 and Cam 2 instant)*

---

## Security & Post-Event Cleanup

- **Protect your stream:** In production, uncomment `srtPublishPassphrase` and `srtReadPassphrase` in `obs/mediamtx.example.yml` and pass `&passphrase=...` on the SRT URLs so strangers cannot push or read your feed.
- **Never commit secrets:** Keep server IPs, `.pem` SSH keys, and passphrases out of Git repositories.
- **Shut down after the wedding:** Stop/terminate the cloud VM once the event ends to avoid ongoing billing.

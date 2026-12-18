# Vedanti AI Teacher Robot (Standards 1–12)

End-to-end platform for **Vedanti**, a live classroom mannequin robot powered by a **Raspberry Pi Pico W**, **FastAPI + Gemini 2.5 Flash + ChromaDB RAG** backend hosted on a **BigRock VPS**, and a **React + Tailwind School Command Center**.

## Capabilities
- **Multilingual AI Teacher (Std 1–12)**: Answers student questions in **English, Hindi (हिंदी), or Marathi (मराठी)** — strictly matching the spoken question's language.
- **Physical Actions**:
  - **Greetings** (`Hello`, `Namaste`, `Namaskar`, etc.) → Warm reply in the same language + **servo handshake** (`GPIO 18`).
  - **Movement commands** (`Move forward`, `Aage badho`, `Pudhe chala`, `Stop`, etc.) → Drives the **4-motor base** (`GPIO 2–5` PWM, `GPIO 6–9` enables) safely with auto-stop timers.
- **Always-On Audio Streaming**: Pico W streams 16 kHz PCM from the I2S microphone (`GPIO 14–16`) over WebSocket to the VPS; server-side VAD detects speech, routes through Gemini + RAG, and streams back natural `edge-tts` Indian voices (`en-IN`, `hi-IN`, `mr-IN`) to the I2S speaker (`GPIO 10–12`).
- **Developer OLED (`GPIO 0–1`, `0x3C`)**: Displays live Wi-Fi, VPS connection, active Standard, language, and state (`LISTENING`, `THINKING`, `SPEAKING`, `HANDSHAKE`, `MOVING`).
- **School RAG Dashboard**: Upload `.pdf`, `.docx`, `.txt`, or `.md` textbooks/notes tagged by Standard (1–12) & Subject, monitor live Q&A logs, change active class Standard, mute mic, or remotely control Vedanti.

---

## Project Layout
```
vedanti-pggai/
├── backend/              # FastAPI server, Gemini NLU, ChromaDB RAG, Edge-TTS, VAD
├── frontend/             # React + TypeScript + Tailwind School Dashboard
├── pico w/               # Raspberry Pi Pico W MicroPython firmware + hardware tests
├── nginx/vedanti.conf    # Optional Nginx HTTPS/WSS reverse proxy config
├── Dockerfile            # Production multi-stage image (Dashboard + Backend + FFmpeg)
├── docker-compose.yml    # BigRock VPS deployment manifest
└── .env.example          # Environment configuration template
```

---

## 1. Deploying on BigRock VPS (Docker)

1. SSH into your BigRock VPS and install Docker + Docker Compose (`docker compose version`).
2. Clone/copy this repository to `/opt/vedanti` on the VPS.
3. Create `.env` from `.env.example`:
   ```bash
   cp .env.example .env
   nano .env
   ```
   Set:
   - `GEMINI_API_KEY` (your paid Gemini API key)
   - `ROBOT_AUTH_TOKEN` (strong random secret shared with `pico w/config.py`)
   - `DASHBOARD_ACCESS_PIN` (PIN for school teachers/admins)
4. Start the stack:
   ```bash
   docker compose up -d --build
   ```
5. Open `http://<YOUR_VPS_IP>:8000` in your browser to access the **School Command Center**.
   *(For domain HTTPS/WSS, copy `nginx/vedanti.conf` to `/etc/nginx/sites-available/vedanti` and run `certbot --nginx`.)*

---

## 2. Flashing the Raspberry Pi Pico W

1. Ensure MicroPython firmware for **Raspberry Pi Pico W** is flashed on the board.
2. Copy `pico w/config.example.py` to `pico w/config.py` and edit:
   - `WIFI_SSID` and `WIFI_PASSWORD`
   - `BACKEND_WS_URL` (e.g., `ws://<YOUR_VPS_IP>:8000/ws/robot` or `wss://vedanti.yourschool.in/ws/robot`)
   - `ROBOT_AUTH_TOKEN` (must match `.env`)
3. Upload these files from `pico w/` to the Pico W root filesystem (using Thonny or `mpremote`):
   - `ssd1306.py`
   - `config.py`
   - `ws_client.py`
   - `hal.py`
   - `main.py`
4. Reset/power the Pico W — `main.py` auto-starts, connects to Wi-Fi and your BigRock VPS, and shows live status on the developer OLED.

---

## 3. Local Development & Testing

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pytest
uvicorn app.main:app --reload --port 8000
```
*(Ensure `ffmpeg` is installed on PATH for local TTS playback streaming.)*

### Frontend
```bash
cd frontend
npm install
npm run dev
```

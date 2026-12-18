"""
PC Robot Simulator for Vedanti (test on Windows/Mac/Linux before flashing Pico W).

Uses your PC's microphone and speakers to emulate the exact Pico W WebSocket protocol:
  - Streams 16kHz 16-bit mono PCM chunks (1024 bytes / 32ms) to /ws/robot
  - Mutes mic stream during tts_start..tts_end (echo prevention)
  - Plays incoming 16kHz PCM audio through PC speakers
  - Prints simulated OLED, 4-motor base, and handshake servo actions

Run:
  cd backend
  .\\.venv\\Scripts\\python.exe pc_robot_sim.py
"""

import asyncio
import json
import sys
from pathlib import Path

import sounddevice as sd
import websockets

from app.config import get_settings

SAMPLE_RATE = 16000
BLOCK_SAMPLES = 512  # 512 samples * 2 bytes = 1024 bytes (32ms), identical to Pico W


async def run_simulator(ws_url: str) -> None:
    loop = asyncio.get_running_loop()
    mic_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=64)
    is_speaking = False
    spk_stream: sd.RawOutputStream | None = None

    def mic_callback(indata, frames, time_info, status):
        if is_speaking:
            return
        data = bytes(indata)
        try:
            loop.call_soon_threadsafe(mic_queue.put_nowait, data)
        except asyncio.QueueFull:
            pass

    print(f"[SIM] Connecting to {ws_url.split('?')[0]} ...")
    async with websockets.connect(ws_url, max_size=None) as ws:
        print("[SIM] Connected! Speak into your PC microphone (English / Hindi / Marathi).")
        print("[SIM] Try saying: 'Hello Vedanti', 'Move forward', or 'What is photosynthesis?'")
        print("[SIM] Press Ctrl+C to stop.\n")

        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=BLOCK_SAMPLES,
            channels=1,
            dtype="int16",
            callback=mic_callback,
        ):
            async def sender():
                while True:
                    chunk = await mic_queue.get()
                    if not is_speaking:
                        await ws.send(chunk)

            async def receiver():
                nonlocal is_speaking, spk_stream
                async for message in ws:
                    if isinstance(message, bytes):
                        if spk_stream is None:
                            spk_stream = sd.RawOutputStream(
                                samplerate=SAMPLE_RATE,
                                channels=1,
                                dtype="int16",
                            )
                            spk_stream.start()
                        await asyncio.to_thread(spk_stream.write, message)
                    else:
                        msg = json.loads(message)
                        mtype = msg.get("type")
                        if mtype == "oled":
                            print(
                                f"[OLED] {msg.get('line1', '')} | "
                                f"{msg.get('line2', '')} | {msg.get('line3', '')}"
                            )
                        elif mtype == "action":
                            action = msg.get("action")
                            if action == "handshake":
                                print("[SERVO] >>> HANDSHAKE WAVE (Pin 18) <<<")
                            else:
                                print(
                                    f"[MOTORS] >>> {str(action).upper()} "
                                    f"(speed={msg.get('speed')}, duration={msg.get('duration_ms')}ms) <<<"
                                )
                        elif mtype == "tts_start":
                            is_speaking = True
                            while not mic_queue.empty():
                                try:
                                    mic_queue.get_nowait()
                                except asyncio.QueueEmpty:
                                    break
                            spk_stream = sd.RawOutputStream(
                                samplerate=SAMPLE_RATE,
                                channels=1,
                                dtype="int16",
                            )
                            spk_stream.start()
                            print(f"[SPEAKER] Playing reply ({msg.get('language')})...")
                        elif mtype == "tts_end":
                            if spk_stream is not None:
                                await asyncio.sleep(0.15)
                                spk_stream.stop()
                                spk_stream.close()
                                spk_stream = None
                            is_speaking = False
                            print("[MIC] Listening again...\n")

            await asyncio.gather(sender(), receiver())


def main() -> None:
    settings = get_settings()
    base_url = "ws://127.0.0.1:8000/ws/robot"
    url = f"{base_url}?token={settings.robot_auth_token}"
    try:
        asyncio.run(run_simulator(url))
    except KeyboardInterrupt:
        print("\n[SIM] Stopped.")
    except Exception as exc:
        print(f"[SIM] Connection/Audio error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

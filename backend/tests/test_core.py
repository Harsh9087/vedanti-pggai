import io
import wave
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.main import app
from app.schemas import AudioUnderstandingResult
from app.services.rag_service import chunk_text, extract_text_from_file
from app.services.vad import StreamingVAD, pcm_to_wav


def test_vad_detects_speech_and_silence():
    vad = StreamingVAD(
        sample_rate=16000,
        energy_threshold=500,
        silence_ms=200,
        min_speech_ms=100,
        max_utterance_ms=5000,
        pre_roll_chunks=2,
    )
    silence = np.zeros(320, dtype=np.int16).tobytes()
    t = np.arange(320, dtype=np.float32) / 16000.0
    voice = (np.sin(2 * np.pi * 440.0 * t) * 2000).astype(np.int16).tobytes()

    assert vad.push_chunk(silence) is None
    for _ in range(8):
        assert vad.push_chunk(voice) is None

    utterance = None
    for _ in range(15):
        res = vad.push_chunk(silence)
        if res is not None:
            utterance = res
            break

    assert utterance is not None
    wav_bytes = pcm_to_wav(utterance, 16000)
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 16000
        assert wf.getsampwidth() == 2


def test_chunk_text_and_txt_extraction():
    sample = "Photosynthesis converts sunlight into chemical energy. " * 40
    extracted = extract_text_from_file("science.txt", sample.encode("utf-8"))
    chunks = chunk_text(extracted, chunk_size=300, overlap=50)
    assert len(chunks) >= 4
    assert all(len(c) <= 320 for c in chunks)


def test_api_auth_logs_and_mocked_rag_query(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DASHBOARD_ACCESS_PIN", "9999")
    monkeypatch.setenv("ROBOT_AUTH_TOKEN", "test-robot-token")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key-for-test")

    # Reset cached settings
    from app import config as cfg_mod
    cfg_mod.get_settings.cache_clear()

    with TestClient(app) as client:
        # Health is public
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        # Unauthorized without PIN
        assert client.get("/api/robot/status").status_code == 401

        # Authorized with PIN
        headers = {"X-Dashboard-Pin": "9999"}
        status_res = client.get("/api/robot/status", headers=headers)
        assert status_res.status_code == 200
        assert status_res.json()["state"] == "offline"

        # Mock Gemini & RAG for Marathi greeting + question tests
        from app.main import state

        def fake_understand_text(text: str, history=None) -> AudioUnderstandingResult:
            if "नमस्कार" in text:
                return AudioUnderstandingResult(
                    transcript=text,
                    language="mr",
                    intent="greeting",
                    quick_reply="नमस्कार! मी वेदांती आहे, तुमची एआय शिक्षिका.",
                )
            return AudioUnderstandingResult(
                transcript=text,
                language="hi",
                intent="question",
                search_query="photosynthesis",
            )

        monkeypatch.setattr(state.gemini, "understand_text", fake_understand_text)
        monkeypatch.setattr(state.rag, "retrieve", lambda *args, **kwargs: [])
        monkeypatch.setattr(
            state.gemini,
            "answer_teacher_question",
            lambda **kwargs: "प्रकाश संश्लेषण वह प्रक्रिया है जिससे पौधे अपना भोजन बनाते हैं।",
        )

        greet_res = client.post(
            "/api/rag/query",
            headers=headers,
            json={"question": "नमस्कार वेदांती", "standard": "5"},
        )
        assert greet_res.status_code == 200
        assert greet_res.json()["language"] == "mr"
        assert greet_res.json()["action"] == "handshake"

        q_res = client.post(
            "/api/rag/query",
            headers=headers,
            json={"question": "प्रकाश संश्लेषण क्या है?", "standard": "7"},
        )
        assert q_res.status_code == 200
        assert q_res.json()["language"] == "hi"
        assert q_res.json()["action"] == "none"

        logs = client.get("/api/logs", headers=headers).json()
        assert len(logs) == 2

        # Verify direct text knowledge ingestion + list + delete
        monkeypatch.setattr(
            state.rag,
            "_embed_texts",
            lambda texts: [[0.1] * 8 for _ in texts],
        )
        txt_res = client.post(
            "/api/documents/text",
            headers=headers,
            json={
                "title": "School Principal Info",
                "content": "The principal of Pujniya Golwalkar Guruji AI Public School is Dr. Kulkarni.",
                "standard": "All",
                "subject": "General",
                "language": "en",
            },
        )
        assert txt_res.status_code == 200
        doc_id = txt_res.json()["id"]
        assert txt_res.json()["filename"] == "School Principal Info.txt"
        assert len(client.get("/api/documents", headers=headers).json()) == 1
        assert client.delete(f"/api/documents/{doc_id}", headers=headers).status_code == 200

        # Verify robot WebSocket accepts valid token and updates live status
        with client.websocket_connect("/ws/robot?token=test-robot-token") as ws:
            hello = ws.receive_json()
            assert hello["type"] == "oled"
            st = client.get("/api/robot/status", headers=headers).json()
            assert st["connected"] is True
            assert st["state"] == "listening"

        st_after = client.get("/api/robot/status", headers=headers).json()
        assert st_after["connected"] is False
        assert st_after["state"] == "offline"

    cfg_mod.get_settings.cache_clear()

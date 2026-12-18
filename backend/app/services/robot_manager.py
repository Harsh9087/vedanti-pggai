import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import WebSocket

from ..config import Settings
from ..db import Database
from ..schemas import AudioUnderstandingResult, LanguageCode, RobotStateType
from .gemini_service import GeminiService
from .rag_service import RAGService
from .tts_service import TTSService
from .vad import StreamingVAD, pcm_to_wav

logger = logging.getLogger(__name__)


class RobotManager:
    """Coordinates live Pico W WebSocket streaming, VAD, Gemini RAG, TTS, and Dashboard updates."""

    def __init__(
        self,
        settings: Settings,
        db: Database,
        rag: RAGService,
        gemini: GeminiService,
        tts: TTSService,
    ) -> None:
        self.settings = settings
        self.db = db
        self.rag = rag
        self.gemini = gemini
        self.tts = tts

        self.robot_ws: Optional[WebSocket] = None
        self.dashboard_clients: Set[WebSocket] = set()

        self.state: RobotStateType = "offline"
        self.muted: bool = False
        self.active_standard: str = "All"
        self.last_language: LanguageCode = "en"
        self.mic_rms: float = 0.0
        self.robot_ip: Optional[str] = None
        self.connected_at: Optional[float] = None

        self._vad = StreamingVAD(
            sample_rate=settings.audio_sample_rate,
            energy_threshold=settings.vad_energy_threshold,
            silence_ms=settings.vad_silence_ms,
            min_speech_ms=settings.vad_min_speech_ms,
            max_utterance_ms=settings.vad_max_utterance_ms,
        )
        self._process_lock = asyncio.Lock()
        self._last_rms_broadcast = 0.0

    def status_payload(self) -> Dict[str, Any]:
        return {
            "type": "status",
            "connected": self.robot_ws is not None,
            "state": self.state,
            "muted": self.muted,
            "active_standard": self.active_standard,
            "last_language": self.last_language,
            "mic_rms": round(self.mic_rms, 1),
            "robot_ip": self.robot_ip,
            "uptime_sec": int(time.time() - self.connected_at)
            if self.connected_at
            else 0,
        }

    async def broadcast_dashboard(self, payload: Dict[str, Any]) -> None:
        if not self.dashboard_clients:
            return
        stale: List[WebSocket] = []
        for ws in list(self.dashboard_clients):
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.dashboard_clients.discard(ws)

    async def set_state(self, new_state: RobotStateType) -> None:
        self.state = new_state
        await self.broadcast_dashboard(self.status_payload())

    async def send_robot_json(self, payload: Dict[str, Any]) -> bool:
        if not self.robot_ws:
            return False
        try:
            await self.robot_ws.send_json(payload)
            return True
        except Exception as exc:
            logger.warning("Failed sending JSON to robot: %s", exc)
            return False

    async def send_oled(self, line1: str, line2: str = "", line3: str = "") -> None:
        await self.send_robot_json(
            {
                "type": "oled",
                "line1": line1[:18],
                "line2": line2[:18],
                "line3": line3[:18],
            }
        )

    async def register_robot(self, ws: WebSocket, client_ip: str) -> None:
        if self.robot_ws is not None:
            try:
                await self.robot_ws.close(code=1000, reason="Replaced by new robot connection")
            except Exception:
                pass
        self.robot_ws = ws
        self.robot_ip = client_ip
        self.connected_at = time.time()
        self._vad.reset()
        await self.set_state("muted" if self.muted else "listening")
        await self.send_oled(
            "[ MUTED ]" if self.muted else "[ LISTENING ]",
            f"STD: {self.active_standard}",
            "READY FOR VOICE",
        )

    async def unregister_robot(self, ws: WebSocket) -> None:
        if self.robot_ws is ws:
            self.robot_ws = None
            self.robot_ip = None
            self.connected_at = None
            self.mic_rms = 0.0
            self._vad.reset()
            await self.set_state("offline")

    async def handle_audio_frame(self, pcm_chunk: bytes) -> None:
        if self.muted or self._process_lock.locked() or self.state in {"speaking", "thinking"}:
            return

        was_in_speech = self._vad._in_speech
        utterance = self._vad.push_chunk(pcm_chunk)
        self.mic_rms = self._vad.last_rms

        if not was_in_speech and self._vad._in_speech:
            await self.send_oled(
                "[ LISTENING ]",
                "HEARING VOICE...",
                f"STD: {self.active_standard}",
            )

        now = time.monotonic()
        if now - self._last_rms_broadcast >= 0.15:
            self._last_rms_broadcast = now
            await self.broadcast_dashboard(
                {"type": "meter", "mic_rms": round(self.mic_rms, 1)}
            )

        if utterance:
            asyncio.create_task(self._process_utterance(utterance))

    async def warm_tts_cache(self) -> None:
        """Pre-synthesize common movement and greeting replies so they play with 0ms TTS wait."""
        intents = ("greeting", "move_forward", "move_backward", "turn_left", "turn_right", "stop")
        langs: tuple[LanguageCode, ...] = ("en", "hi", "mr")
        tasks = [
            self.tts.synthesize_pcm(self._fallback_reply(intent, lang), lang)
            for intent in intents
            for lang in langs
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        warmed = sum(1 for r in results if isinstance(r, bytes) and len(r) > 0)
        logger.info("Pre-warmed %d standard TTS phrases", warmed)

    async def _process_utterance(self, pcm_bytes: bytes) -> None:
        if self._process_lock.locked():
            return

        async with self._process_lock:
            started = time.perf_counter()
            await self.set_state("thinking")
            await self.send_oled("[ THINKING... ]", "PROCESSING AI", f"STD: {self.active_standard}")

            try:
                wav_bytes = pcm_to_wav(pcm_bytes, self.settings.audio_sample_rate)
                try:
                    (self.settings.data_dir / "last_utterance.wav").write_bytes(wav_bytes)
                except Exception:
                    pass
                history = self._recent_history()
                has_docs = self.rag.collection.count() > 0
                nlu: AudioUnderstandingResult = await asyncio.to_thread(
                    self.gemini.understand_audio,
                    wav_bytes,
                    history,
                    not has_docs,
                )
                logger.info(
                    "Gemini NLU: bytes=%d intent=%s lang=%s transcript=%r",
                    len(wav_bytes),
                    nlu.intent,
                    nlu.language,
                    nlu.transcript,
                )

                if nlu.intent == "noise" or not nlu.transcript.strip():
                    await self.set_state("muted" if self.muted else "listening")
                    await self.send_oled(
                        "[ MUTED ]" if self.muted else "[ LISTENING ]",
                        f"STD: {self.active_standard}",
                        "READY FOR VOICE",
                    )
                    return

                self.last_language = nlu.language
                action = self._intent_to_action(nlu.intent)
                sources: List[str] = []

                if nlu.intent == "question":
                    if not has_docs and nlu.quick_reply.strip():
                        reply = nlu.quick_reply.strip()
                    else:
                        query = nlu.search_query or nlu.transcript
                        chunks = await asyncio.to_thread(
                            self.rag.retrieve,
                            query,
                            standard=self.active_standard,
                            top_k=4,
                        )
                        sources = list(
                            dict.fromkeys(
                                f"{c.filename} (Std {c.standard})" for c in chunks
                            )
                        )
                        reply = await asyncio.to_thread(
                            self.gemini.answer_teacher_question,
                            question=nlu.transcript,
                            language=nlu.language,
                            standard=self.active_standard,
                            rag_chunks=chunks,
                            history=history,
                        )
                elif nlu.intent in {"greeting", "move_forward", "move_backward", "turn_left", "turn_right", "stop"}:
                    # Pre-warmed deterministic phrase gives instant 0ms TTS playback
                    reply = self._fallback_reply(nlu.intent, nlu.language)
                else:
                    reply = nlu.quick_reply or self._fallback_reply(nlu.intent, nlu.language)

                latency_ms = int((time.perf_counter() - started) * 1000)

                log_entry = self.db.add_log(
                    source="robot",
                    language=nlu.language,
                    intent=nlu.intent,
                    action=action,
                    transcript=nlu.transcript,
                    reply=reply,
                    sources=sources,
                    latency_ms=latency_ms,
                )
                await self.broadcast_dashboard(
                    {"type": "log", "log": log_entry.model_dump(mode="json")}
                )

                await self._execute_robot_response(
                    action=action,
                    reply=reply,
                    language=nlu.language,
                )

            except Exception as exc:
                logger.exception("Error processing robot utterance: %s", exc)
                await self.broadcast_dashboard(
                    {"type": "error", "message": f"Audio pipeline error: {exc}"}
                )
                await self.send_oled("ERROR", str(exc)[:18], "RETRYING...")
            finally:
                self._vad.reset()
                if self.robot_ws:
                    await self.set_state("muted" if self.muted else "listening")
                    await self.send_oled(
                        "[ MUTED ]" if self.muted else "[ LISTENING ]",
                        f"LANG:{self.last_language.upper()} STD:{self.active_standard}",
                        "READY FOR VOICE",
                    )

    async def _execute_robot_response(
        self, *, action: str, reply: str, language: LanguageCode
    ) -> None:
        if action == "handshake":
            await self.set_state("handshake")
            await self.send_oled("GREETING!", f"LANG: {language.upper()}", "HANDSHAKE...")
            await self.send_robot_json({"type": "action", "action": "handshake"})
        elif action in {"move_forward", "move_backward", "turn_left", "turn_right", "stop"}:
            await self.set_state("moving")
            await self.send_oled("MOVING", action.upper(), f"LANG: {language.upper()}")
            await self.send_robot_json(
                {
                    "type": "action",
                    "action": action,
                    "duration_ms": 1800,
                    "speed": 35,
                }
            )

        if reply and self.robot_ws:
            await self.set_state("speaking")
            await self.send_oled("[ SPEAKING... ]", f"LANG: {language.upper()}", f"STD: {self.active_standard}")
            await self.send_robot_json({"type": "tts_start", "language": language})
            try:
                async for chunk in self.tts.stream_pcm_chunks(reply, language):
                    if not self.robot_ws:
                        break
                    await self.robot_ws.send_bytes(chunk)
                    # Gentle pacing for 16kHz 16-bit mono (2048 bytes = 64ms audio)
                    await asyncio.sleep(0.02)
            finally:
                await self.send_robot_json({"type": "tts_end"})

    async def execute_dashboard_command(
        self,
        *,
        command: str,
        text: Optional[str] = None,
        language: LanguageCode = "en",
        standard: Optional[str] = None,
        muted: Optional[bool] = None,
        duration_ms: int = 1800,
        speed: int = 35,
    ) -> Dict[str, Any]:
        if command == "set_mute":
            self.muted = bool(muted) if muted is not None else not self.muted
            if self.robot_ws:
                await self.set_state("muted" if self.muted else "listening")
                await self.send_oled(
                    "VEDANTI ONLINE",
                    f"STD: {self.active_standard}",
                    "MUTED" if self.muted else "LISTENING...",
                )
            else:
                await self.broadcast_dashboard(self.status_payload())
            return {"ok": True, "muted": self.muted}

        if command == "set_standard":
            self.active_standard = standard or "All"
            await self.broadcast_dashboard(self.status_payload())
            if self.robot_ws:
                await self.send_oled(
                    "VEDANTI ONLINE",
                    f"STD: {self.active_standard}",
                    "MUTED" if self.muted else "LISTENING...",
                )
            return {"ok": True, "active_standard": self.active_standard}

        if command == "speak":
            if not text or not text.strip():
                return {"ok": False, "detail": "Text is required for speak command."}
            async with self._process_lock:
                await self._execute_robot_response(
                    action="none", reply=text.strip(), language=language
                )
                if self.robot_ws:
                    await self.set_state("muted" if self.muted else "listening")
            return {"ok": True, "connected": self.robot_ws is not None}

        if command == "handshake":
            sent = await self.send_robot_json({"type": "action", "action": "handshake"})
            await self.send_oled("DASHBOARD CMD", "HANDSHAKE", "")
            return {"ok": True, "sent_to_robot": sent}

        if command in {"move_forward", "move_backward", "turn_left", "turn_right", "stop"}:
            sent = await self.send_robot_json(
                {
                    "type": "action",
                    "action": command,
                    "duration_ms": duration_ms,
                    "speed": speed,
                }
            )
            await self.send_oled("DASHBOARD CMD", command.upper(), "")
            return {"ok": True, "sent_to_robot": sent}

        return {"ok": False, "detail": f"Unknown command: {command}"}

    def _recent_history(self, limit: int = 8) -> List[Tuple[str, str]]:
        logs = self.db.list_logs(limit=limit)
        turns: List[Tuple[str, str]] = []
        for entry in reversed(logs):
            if entry.transcript and entry.reply:
                turns.append((entry.transcript, entry.reply))
        return turns

    async def process_text_query(
        self,
        *,
        question: str,
        standard: Optional[str] = None,
        speak_on_robot: bool = False,
    ) -> Dict[str, Any]:
        started = time.perf_counter()
        target_std = standard or self.active_standard
        history = self._recent_history()
        nlu = await asyncio.to_thread(self.gemini.understand_text, question, history)
        action = self._intent_to_action(nlu.intent)
        sources: List[str] = []

        if nlu.intent == "question":
            query = nlu.search_query or question
            chunks = await asyncio.to_thread(
                self.rag.retrieve, query, standard=target_std, top_k=4
            )
            sources = list(
                dict.fromkeys(f"{c.filename} (Std {c.standard})" for c in chunks)
            )
            reply = await asyncio.to_thread(
                self.gemini.answer_teacher_question,
                question=question,
                language=nlu.language,
                standard=target_std,
                rag_chunks=chunks,
                history=history,
            )
        else:
            reply = nlu.quick_reply or self._fallback_reply(nlu.intent, nlu.language)

        latency_ms = int((time.perf_counter() - started) * 1000)

        log_entry = self.db.add_log(
            source="dashboard",
            language=nlu.language,
            intent=nlu.intent,
            action=action,
            transcript=question,
            reply=reply,
            sources=sources,
            latency_ms=latency_ms,
        )
        await self.broadcast_dashboard(
            {"type": "log", "log": log_entry.model_dump(mode="json")}
        )

        if speak_on_robot and self.robot_ws:
            async with self._process_lock:
                await self._execute_robot_response(
                    action=action, reply=reply, language=nlu.language
                )
                await self.set_state("muted" if self.muted else "listening")

        return {
            "language": nlu.language,
            "intent": nlu.intent,
            "action": action,
            "reply": reply,
            "sources": sources,
            "latency_ms": latency_ms,
        }

    @staticmethod
    def _intent_to_action(intent: str) -> str:
        if intent == "greeting":
            return "handshake"
        if intent in {"move_forward", "move_backward", "turn_left", "turn_right", "stop"}:
            return intent
        return "none"

    @staticmethod
    def _fallback_reply(intent: str, language: LanguageCode) -> str:
        replies = {
            "greeting": {
                "en": "Hello! I am Vedanti, your AI teacher. Nice to meet you!",
                "hi": "नमस्ते! मैं वेदांती हूँ, आपकी एआई शिक्षिका। आपसे मिलकर बहुत खुशी हुई!",
                "mr": "नमस्कार! मी वेदांती आहे, तुमची एआय शिक्षिका. तुम्हाला भेटून खूप आनंद झाला!",
            },
            "move_forward": {
                "en": "Sure, moving forward now.",
                "hi": "जी हाँ, मैं अब आगे बढ़ रही हूँ।",
                "mr": "हो नक्कीच, मी आता पुढे येत आहे.",
            },
            "move_backward": {
                "en": "Moving backward carefully.",
                "hi": "मैं सावधानी से पीछे जा रही हूँ।",
                "mr": "मी काळजीपूर्वक मागे जात आहे.",
            },
            "turn_left": {
                "en": "Turning left now.",
                "hi": "अब बाएँ मुड़ रही हूँ।",
                "mr": "आता डावीकडे वळत आहे.",
            },
            "turn_right": {
                "en": "Turning right now.",
                "hi": "अब दाएँ मुड़ रही हूँ।",
                "mr": "आता उजवीकडे वळत आहे.",
            },
            "stop": {
                "en": "Stopping now.",
                "hi": "मैं अभी रुक रही हूँ।",
                "mr": "मी आत्ता थांबत आहे.",
            },
        }
        return replies.get(intent, {}).get(language, "Okay!")

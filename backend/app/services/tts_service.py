import asyncio
import logging
import re
import shutil
from typing import AsyncIterator, List

import edge_tts

from ..schemas import LanguageCode

logger = logging.getLogger(__name__)

VOICE_MAP: dict[LanguageCode, str] = {
    "en": "en-IN-NeerjaExpressiveNeural",
    "hi": "hi-IN-SwaraNeural",
    "mr": "mr-IN-AarohiNeural",
}


def _split_sentences(text: str) -> List[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?।])\s+", text.strip()) if p.strip()]
    if len(parts) <= 1:
        return parts
    # Keep first sentence standalone for fastest time-to-first-audio, group remainder
    return [parts[0], " ".join(parts[1:])]


class TTSService:
    """Synthesizes natural Indian English / Hindi / Marathi speech into 16kHz 16-bit mono PCM."""

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self._cache: dict[tuple[str, LanguageCode], bytes] = {}

    async def synthesize_pcm(self, text: str, language: LanguageCode) -> bytes:
        clean_text = text.strip()
        if not clean_text:
            return b""

        key = (clean_text, language)
        if key in self._cache:
            return self._cache[key]

        voice = VOICE_MAP.get(language, VOICE_MAP["en"])
        communicate = edge_tts.Communicate(
            clean_text, voice=voice, rate="+5%", pitch="+12Hz"
        )

        mp3_chunks = bytearray()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                mp3_chunks.extend(chunk["data"])

        if not mp3_chunks:
            return b""

        pcm = await self._mp3_to_pcm16(bytes(mp3_chunks))
        if len(self._cache) >= 128:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = pcm
        return pcm

    async def stream_pcm_chunks(
        self, text: str, language: LanguageCode, chunk_size: int = 2048
    ) -> AsyncIterator[bytes]:
        segments = _split_sentences(text)
        if not segments:
            return

        tasks = [
            asyncio.create_task(self.synthesize_pcm(seg, language))
            for seg in segments
        ]
        try:
            for task in tasks:
                pcm = await task
                for i in range(0, len(pcm), chunk_size):
                    yield pcm[i : i + chunk_size]
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()

    async def _mp3_to_pcm16(self, mp3_bytes: bytes) -> bytes:
        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            raise RuntimeError(
                "ffmpeg is required on the server to transcode TTS audio to 16kHz PCM."
            )

        proc = await asyncio.create_subprocess_exec(
            ffmpeg_bin,
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-ac",
            "1",
            "-ar",
            str(self.sample_rate),
            "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await proc.communicate(mp3_bytes)
        if proc.returncode != 0:
            err = stderr.decode("utf-8", errors="ignore")
            logger.error("ffmpeg failed: %s", err)
            raise RuntimeError(f"ffmpeg transcoding failed: {err}")
        return stdout

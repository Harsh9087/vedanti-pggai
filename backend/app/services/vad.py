import io
import wave
from collections import deque
from typing import Deque, Optional

import numpy as np


def pcm_to_wav(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw 16-bit signed little-endian mono PCM bytes in a WAV container (DC-centered)."""
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    samples = np.frombuffer(pcm_bytes[:usable], dtype=np.int16).astype(np.float32)
    if samples.size > 0:
        samples = samples - np.mean(samples)
        samples = np.clip(samples, -32768, 32767).astype(np.int16)
        clean_pcm = samples.tobytes()
    else:
        clean_pcm = pcm_bytes

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(clean_pcm)
    return buf.getvalue()


class StreamingVAD:
    """Lightweight energy-based Voice Activity Detector for 16kHz 16-bit mono PCM."""

    def __init__(
        self,
        sample_rate: int = 16000,
        energy_threshold: int = 550,
        silence_ms: int = 900,
        min_speech_ms: int = 350,
        max_utterance_ms: int = 12000,
        pre_roll_chunks: int = 8,
    ) -> None:
        self.sample_rate = sample_rate
        self.energy_threshold = energy_threshold
        self.silence_samples = int(sample_rate * silence_ms / 1000)
        self.min_speech_bytes = int(sample_rate * 2 * min_speech_ms / 1000)
        self.max_utterance_bytes = int(sample_rate * 2 * max_utterance_ms / 1000)

        self._pre_roll: Deque[bytes] = deque(maxlen=pre_roll_chunks)
        self._buffer = bytearray()
        self._in_speech = False
        self._voiced_streak = 0
        self._trailing_silence_samples = 0
        self.last_rms: float = 0.0

    def reset(self) -> None:
        self._pre_roll.clear()
        self._buffer.clear()
        self._in_speech = False
        self._voiced_streak = 0
        self._trailing_silence_samples = 0

    def push_chunk(self, pcm_chunk: bytes) -> Optional[bytes]:
        """
        Feed a raw PCM chunk (16-bit signed LE mono).
        Returns complete utterance PCM bytes when an utterance finishes, else None.
        """
        if not pcm_chunk or len(pcm_chunk) < 2:
            return None

        usable_len = len(pcm_chunk) - (len(pcm_chunk) % 2)
        samples = np.frombuffer(pcm_chunk[:usable_len], dtype=np.int16)
        if samples.size == 0:
            return None

        ac = samples.astype(np.float32)
        ac -= float(np.mean(ac))
        rms = float(np.sqrt(np.mean(ac**2)))
        self.last_rms = rms
        is_voice = rms >= self.energy_threshold

        if not self._in_speech:
            self._pre_roll.append(pcm_chunk[:usable_len])
            if is_voice:
                self._voiced_streak += 1
                if self._voiced_streak >= 2:
                    self._in_speech = True
                    self._trailing_silence_samples = 0
                    self._buffer.clear()
                    for pre in self._pre_roll:
                        self._buffer.extend(pre)
                    self._pre_roll.clear()
            else:
                self._voiced_streak = 0
            return None

        self._buffer.extend(pcm_chunk[:usable_len])

        if is_voice:
            self._trailing_silence_samples = 0
        else:
            self._trailing_silence_samples += samples.size

        if (
            self._trailing_silence_samples >= self.silence_samples
            or len(self._buffer) >= self.max_utterance_bytes
        ):
            utterance = bytes(self._buffer)
            self.reset()
            if len(utterance) >= self.min_speech_bytes:
                return utterance
        return None

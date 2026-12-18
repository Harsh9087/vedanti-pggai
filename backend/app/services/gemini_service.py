import logging
from typing import List, Optional, Tuple

from google import genai
from google.genai import types

from ..config import Settings
from ..schemas import AudioUnderstandingResult, LanguageCode
from .rag_service import RetrievedChunk

logger = logging.getLogger(__name__)

LANGUAGE_NAMES: dict[LanguageCode, str] = {
    "en": "English",
    "hi": "Hindi (in Devanagari script)",
    "mr": "Marathi (in Devanagari script)",
}

AUDIO_SYSTEM_PROMPT = """You are the perception & intent router for Vedanti, a live classroom humanoid AI teacher robot for Standards 1 to 12 in India.
Listen carefully to the audio clip and output strict JSON matching the schema.

Supported languages:
- 'en': English (including Indian English)
- 'hi': Hindi
- 'mr': Marathi

Intent rules:
1. 'greeting': Someone greets Vedanti (e.g. "Hello Vedanti", "Hi", "Good morning", "Namaste", "Namaskar", "कसे आहात", "नमस्ते वेदांती"). Provide a warm 1-sentence greeting reply in the SAME language in quick_reply (use "नमस्कार" in Marathi, "नमस्ते" in Hindi).
2. 'move_forward': Instruction to walk/move/come forward (e.g. "move forward", "walk forward", "come forward", "aage badho", "आगे बढ़ो", "पुढे चल", "पुढे ये"). Confirm politely in the SAME language in quick_reply.
3. 'move_backward': Instruction to move back ("move back", "piche jao", "मागे जा"). Confirm politely in the SAME language in quick_reply.
4. 'turn_left': Instruction to turn left ("turn left", "baye mudo", "डावीकडे वळ"). Confirm in the SAME language.
5. 'turn_right': Instruction to turn right ("turn right", "daye mudo", "उजवीकडे वळ"). Confirm in the SAME language.
6. 'stop': Instruction to stop ("stop", "ruk jao", "थांब"). Confirm in the SAME language.
7. 'question': Any academic question, explanation request, or conversation. Set search_query to a clean concise search query (add helpful English subject keywords alongside Hindi/Marathi terms if needed for syllabus retrieval). If asked to answer directly in quick_reply, provide a concise, natural spoken answer (1 to 3 short sentences, no markdown/bullets/emojis) strictly in the SAME language ('en', 'hi' in Devanagari, or 'mr' in Devanagari), remembering any conversation context provided. Otherwise leave quick_reply empty.
8. 'noise': Silence, tones/beeps, coughing, or unintelligible background noise with no clear spoken words. Set transcript="" and quick_reply="". NEVER invent or guess words if no clear speech is heard.

CRITICAL: quick_reply and transcript MUST strictly match the speaker's language ('en', 'hi', or 'mr'). Vedanti is a female AI teacher — always use feminine grammar in Hindi and Marathi (e.g., "रही हूँ", "कर सकती हूँ", "मी सांगते")."""

TEACHER_SYSTEM_PROMPT = """You are Vedanti, the warm, encouraging, knowledgeable female AI Teacher of Pujniya Golwalkar Guruji AI Public School for students from Standard 1 to Standard 12. Always use feminine first-person grammar in Hindi and Marathi (e.g., "मैं बता रही हूँ", "मी समजावून सांगते").

Strict Rules:
1. LANGUAGE MATCH: You MUST reply ONLY in {target_language}. Never switch languages unless explaining a vocabulary word from another language.
2. SPOKEN DELIVERY: Your output goes straight to a Text-to-Speech speaker. Keep answers crisp and natural (1 to 3 short spoken sentences unless a step-by-step explanation is needed). Do NOT use markdown formatting, asterisks, bullet symbols, emojis, or URLs.
3. CONVERSATION MEMORY & NATURAL FLOW: Remember and refer to the prior turns in this conversation naturally. Do NOT repeat greetings like "Hello there! I am Vedanti" when continuing an ongoing conversation; answer directly like a real one-to-one teacher.
4. GRADE-APPROPRIATE: Active class context is Standard {standard_label}. Adjust depth and simplicity appropriately for school students (Std 1–12).
5. DIRECT & NATURAL KNOWLEDGE: If School Knowledge is provided below, treat those facts as your own direct knowledge and answer straightforwardly (for example: "Our school principal is Dr. Vandana Bhadwaik."). NEVER say "based on the school reference notes", "according to the document", "from the provided text", or "as mentioned in the notes". If the knowledge does not cover the question, answer accurately from your school curriculum knowledge."""


class GeminiService:
    """Interfaces with Gemini 2.5 Flash for audio understanding and multilingual RAG answers."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: Optional[genai.Client] = None

    def _client_instance(self) -> genai.Client:
        if not self.settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        if self._client is None:
            self._client = genai.Client(api_key=self.settings.gemini_api_key)
        return self._client

    def _history_hint(self, history: Optional[List[Tuple[str, str]]]) -> str:
        if not history:
            return ""
        recent = history[-3:]
        lines = [f"Student: {u} | Vedanti: {a}" for u, a in recent]
        return "\n\nRecent conversation context (use to resolve follow-ups like 'it' or 'that' in search_query):\n" + "\n".join(lines)

    def understand_audio(
        self,
        wav_bytes: bytes,
        history: Optional[List[Tuple[str, str]]] = None,
        answer_directly: bool = False,
    ) -> AudioUnderstandingResult:
        client = self._client_instance()
        hint = self._history_hint(history) if answer_directly else ""
        direct_note = (
            " Also answer 'question' intents directly in quick_reply (1-3 crisp spoken sentences, same language, no markdown)."
            if answer_directly
            else ""
        )
        response = client.models.generate_content(
            model=self.settings.gemini_audio_model,
            contents=[
                types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                "Transcribe the student/user speech, detect language (en/hi/mr), classify intent, and generate quick_reply if greeting or movement command."
                + direct_note
                + hint,
            ],
            config=types.GenerateContentConfig(
                system_instruction=AUDIO_SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=AudioUnderstandingResult,
                temperature=0.1,
                thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
            ),
        )
        return response.parsed

    def understand_text(
        self,
        text: str,
        history: Optional[List[Tuple[str, str]]] = None,
    ) -> AudioUnderstandingResult:
        client = self._client_instance()
        hint = self._history_hint(history)
        response = client.models.generate_content(
            model=self.settings.gemini_chat_model,
            contents=[f"User said: {text}{hint}"],
            config=types.GenerateContentConfig(
                system_instruction=AUDIO_SYSTEM_PROMPT,
                response_mime_type="application/json",
                response_schema=AudioUnderstandingResult,
                temperature=0.1,
                thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
            ),
        )
        return response.parsed

    def answer_teacher_question(
        self,
        *,
        question: str,
        language: LanguageCode,
        standard: str,
        rag_chunks: List[RetrievedChunk],
        history: Optional[List[Tuple[str, str]]] = None,
    ) -> str:
        client = self._client_instance()
        target_language = LANGUAGE_NAMES.get(language, "English")
        standard_label = "1 to 12 (General)" if standard == "All" else standard

        if rag_chunks:
            context_blocks = [c.text for c in rag_chunks]
            context_text = "\n\n---\n\n".join(context_blocks)
        else:
            context_text = "None."

        contents: List[types.Content] = []
        if history:
            for prev_user, prev_assistant in history[-8:]:
                contents.append(
                    types.Content(
                        role="user",
                        parts=[types.Part.from_text(text=prev_user)],
                    )
                )
                contents.append(
                    types.Content(
                        role="model",
                        parts=[types.Part.from_text(text=prev_assistant)],
                    )
                )

        prompt = (
            f"School Knowledge:\n{context_text}\n\n"
            f"Student Question ({target_language}): {question}\n\n"
            f"Answer directly and naturally in {target_language} without mentioning notes or documents."
        )
        contents.append(
            types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
        )

        response = client.models.generate_content(
            model=self.settings.gemini_chat_model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=TEACHER_SYSTEM_PROMPT.format(
                    target_language=target_language,
                    standard_label=standard_label,
                ),
                temperature=0.4,
                max_output_tokens=220,
                thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
            ),
        )
        return (response.text or "").strip()

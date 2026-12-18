from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, Field

LanguageCode = Literal["en", "hi", "mr"]
IntentType = Literal[
    "question",
    "greeting",
    "move_forward",
    "move_backward",
    "turn_left",
    "turn_right",
    "stop",
    "noise",
]
RobotStateType = Literal[
    "offline",
    "listening",
    "thinking",
    "speaking",
    "moving",
    "handshake",
    "muted",
]


class AudioUnderstandingResult(BaseModel):
    """Structured extraction from student audio using Gemini multimodal."""

    transcript: str = Field(
        description="Exact transcript of what the speaker said in the original language and script (Latin for English, Devanagari for Hindi or Marathi). Empty if noise."
    )
    language: LanguageCode = Field(
        description="Detected primary spoken language: 'en' (English), 'hi' (Hindi), or 'mr' (Marathi)."
    )
    intent: IntentType = Field(
        description=(
            "Classified intent: "
            "'greeting' for hello/hi/namaste/namaskar/good morning/suprabhat; "
            "'move_forward' for walk/come/go/move forward/aage badho/pudhe chala; "
            "'move_backward' for move back/piche jao/mage ja; "
            "'turn_left' for turn left/baye mudo/davikade vala; "
            "'turn_right' for turn right/daye mudo/ujvikade vala; "
            "'stop' for stop/ruk jao/thamba; "
            "'question' for any educational question or general conversation; "
            "'noise' if unintelligible background noise or silence."
        )
    )
    search_query: str = Field(
        default="",
        description="Clean search query (include English keywords too if helpful for syllabus lookup) when intent is 'question'.",
    )
    quick_reply: str = Field(
        default="",
        description=(
            "If intent is 'greeting' or a movement command ('move_forward', 'move_backward', 'turn_left', 'turn_right', 'stop'), "
            "write a warm, natural spoken reply in the EXACT SAME language ('en', 'hi' in Devanagari, or 'mr' in Devanagari). "
            "Keep it 1-2 short sentences suitable for speech."
        ),
    )


class DocumentMetadata(BaseModel):
    id: str
    filename: str
    standard: str  # "All" or "1".."12"
    subject: str
    language: str
    chunk_count: int
    file_size_bytes: int
    uploaded_at: datetime


class InteractionLog(BaseModel):
    id: int
    created_at: datetime
    source: str  # "robot" | "dashboard"
    language: str
    intent: str
    action: str
    transcript: str
    reply: str
    sources: List[str] = Field(default_factory=list)
    latency_ms: int = 0


class RobotCommandRequest(BaseModel):
    command: Literal[
        "move_forward",
        "move_backward",
        "turn_left",
        "turn_right",
        "stop",
        "handshake",
        "speak",
        "set_mute",
        "set_standard",
    ]
    text: Optional[str] = None
    language: LanguageCode = "en"
    standard: Optional[str] = None
    muted: Optional[bool] = None
    duration_ms: int = Field(default=1800, ge=300, le=5000)
    speed: int = Field(default=35, ge=15, le=70)


class RagQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1500)
    standard: Optional[str] = None
    speak_on_robot: bool = False


class TextKnowledgeRequest(BaseModel):
    title: str = Field(default="School Note", min_length=1, max_length=120)
    content: str = Field(min_length=1, max_length=100000)
    standard: str = "All"
    subject: str = "General"
    language: str = "multi"


class RagQueryResponse(BaseModel):
    language: LanguageCode
    intent: IntentType
    action: str
    reply: str
    sources: List[str]
    latency_ms: int

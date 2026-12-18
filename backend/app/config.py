from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    gemini_audio_model: str = "gemini-3.5-flash-lite"
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_embed_model: str = "gemini-embedding-001"

    robot_auth_token: str = "vedanti-robot-secret-change-me"
    dashboard_access_pin: str = "1234"

    audio_sample_rate: int = 16000
    vad_energy_threshold: int = 550
    vad_silence_ms: int = 650
    vad_min_speech_ms: int = 350
    vad_max_utterance_ms: int = 12000

    data_dir: Path = Path("./data")
    cors_origins: str = "*"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "vedanti.db"

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Everything the backend reads from the environment (or `backend/.env`); every field is in `.env.example`."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # OpenRouter: the LLM behind every agent.
    openrouter_api_key: str = ""
    openrouter_model: str = "z-ai/glm-5.3:free"
    openrouter_fallback_models: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_app_name: str = "voice-chat"
    openrouter_site_url: str = ""
    openrouter_timeout_seconds: float = 60.0

    # LiveKit Inference: hosted speech-to-text and text-to-speech.
    livekit_api_key: str = ""
    livekit_api_secret: str = ""
    livekit_stt_model: str = "deepgram/nova-3"
    livekit_tts_model: str = "cartesia/sonic-3"
    livekit_tts_voice: str = ""

    # Storage.
    redis_url: str = "redis://localhost:6379/0"

    # The appointments API that the agent's tool calls (the backend itself).
    appointments_api_url: str = "http://localhost:8000"

    # WebRTC and turn detection.
    webrtc_stun_url: str = "stun:stun.l.google.com:19302"
    webrtc_speech_threshold: int = Field(default=500, ge=1)
    webrtc_end_of_speech_ms: int = Field(default=700, ge=100)

    # Browser origins allowed to call the API.
    cors_origins: str = "http://localhost:5173"

    @property
    def fallback_models(self) -> list[str]:
        return [model.strip() for model in self.openrouter_fallback_models.split(",") if model.strip()]

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def missing_keys(self) -> list[str]:
        """Names of the provider keys that are not set. The app still starts without them, so chat or voice can
        be tried on its own, but each one is reported at startup."""
        required = {
            "OPENROUTER_API_KEY": self.openrouter_api_key,
            "LIVEKIT_API_KEY": self.livekit_api_key,
            "LIVEKIT_API_SECRET": self.livekit_api_secret,
        }
        return [name for name, value in required.items() if not value]


@lru_cache
def get_settings() -> Settings:
    return Settings()

from pathlib import Path

from app.settings import Settings

ENV_EXAMPLE = Path(__file__).resolve().parents[1] / ".env.example"


def test_every_setting_is_listed_in_env_example() -> None:
    listed = {
        line.split("=", 1)[0]
        for line in ENV_EXAMPLE.read_text().splitlines()
        if "=" in line and not line.startswith("#")
    }

    assert {name.upper() for name in Settings.model_fields} <= listed


def test_missing_keys_are_named() -> None:
    settings = Settings(_env_file=None, openrouter_api_key="set")

    assert settings.missing_keys() == ["LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"]


def test_fallback_models_are_split() -> None:
    settings = Settings(_env_file=None, openrouter_fallback_models="a:free, b:free,")

    assert settings.fallback_models == ["a:free", "b:free"]

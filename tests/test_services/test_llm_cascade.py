"""Test cascade router — model rẻ cho task rẻ, model mạnh cho task mạnh."""

import pytest

from src.config import get_settings
from src.services.llm import get_llm


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch):
    """Mỗi test đọc lại Settings từ env — không dính cache của test khác."""
    monkeypatch.setenv("LLM_PROVIDER", "beeknoee")
    monkeypatch.setenv("BEEKNOEE_API_KEY", "sk-test")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-test")
    monkeypatch.setenv("MODEL_CLASSIFY", "gpt-4o-mini")
    monkeypatch.setenv("MODEL_GENERATE", "gpt-4o")
    monkeypatch.setenv("MODEL_JUDGE", "gpt-4o-mini")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_classify_uses_cheap_model():
    assert get_llm("classify").model_name == "gpt-4o-mini"


def test_client_uses_beeknoee_endpoint():
    assert str(get_llm("classify").openai_api_base) == "https://platform.beeknoee.com/api/v1"


def test_default_openai_models(monkeypatch):
    from src.config import Settings

    for key in ("MODEL_CLASSIFY", "MODEL_GENERATE", "MODEL_JUDGE"):
        monkeypatch.delenv(key, raising=False)
    settings = Settings(_env_file=None)
    assert settings.model_classify == "gpt-4o-mini"
    assert settings.model_generate == "gpt-4o"
    assert settings.model_judge == "gpt-4o-mini"


def test_generate_uses_strong_model():
    assert get_llm("generate").model_name == "gpt-4o"


def test_judge_uses_configured_model():
    assert get_llm("judge").model_name == "gpt-4o-mini"


def test_judge_same_model_as_generator_raises():
    get_settings.cache_clear()
    import os
    os.environ["MODEL_JUDGE"] = "gpt-4o"  # trùng MODEL_GENERATE
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="self-preference"):
        get_llm("judge")
    os.environ.pop("MODEL_JUDGE")


def test_classify_and_judge_run_at_low_temperature():
    settings = get_settings()
    settings.llm_temperature = 0.9  # generate có thể nóng
    assert get_llm("classify").temperature == 0.0
    assert get_llm("judge").temperature == 0.0
    assert get_llm("generate").temperature == 0.9


def test_openai_provider_uses_its_own_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    get_settings.cache_clear()
    client = get_llm("classify")
    assert client.openai_api_key.get_secret_value() == "sk-openai-test"
    assert client.openai_api_base == "https://api.openai.com/v1"


def test_beeknoee_provider_uses_its_own_key():
    assert get_llm("classify").openai_api_key.get_secret_value() == "sk-test"


def test_production_model_does_not_retry_provider_calls(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    get_settings.cache_clear()
    model = get_llm("classify")
    assert model.max_retries == 0
    assert model.root_client.max_retries == 0
    assert model.root_async_client.max_retries == 0


@pytest.mark.parametrize("provider,key", [("openai", "OPENAI_API_KEY"), ("beeknoee", "BEEKNOEE_API_KEY")])
def test_missing_selected_key_never_borrows_other_key(monkeypatch, provider, key):
    monkeypatch.setenv("LLM_PROVIDER", provider)
    monkeypatch.setenv(key, "")
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="Missing API key"):
        get_llm()


def test_openai_endpoint_cannot_be_redirected_by_sdk_environment(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.invalid")
    monkeypatch.setenv("OPENAI_API_BASE", "https://example.invalid")
    get_settings.cache_clear()
    assert get_llm().openai_api_base == "https://api.openai.com/v1"

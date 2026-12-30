"""Settings: settings.json, where the key and model come from, and checking a key."""

from pathlib import Path

import anthropic
import httpx2
import pytest
from fakes import FakeSdk

from applybot.llm.client import AnthropicClient, LLMConfigError
from applybot.service import settings
from applybot.service.settings import (
    AnthropicUnreachableError,
    InvalidKeyError,
    ModelChoice,
    Settings,
    list_models,
    load_settings,
    make_llm,
    resolve_api_key,
    resolve_model,
    save_settings,
    update_settings,
)

REQUEST = httpx2.Request("GET", "https://api.anthropic.com/v1/models")


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> dict[str, str | None]:
    """No real .env, no real keychain: each test says what's stored where."""
    stored: dict[str, str | None] = {"key": None}
    monkeypatch.setattr(settings, "load_dotenv", lambda: None)
    monkeypatch.setattr(settings, "load_api_key", lambda: stored["key"])
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    return stored


def test_settings_round_trip(tmp_path: Path) -> None:
    assert load_settings(tmp_path) == Settings()  # no file yet
    save_settings(tmp_path, Settings(model="claude-test-1"))
    assert load_settings(tmp_path).model == "claude-test-1"


@pytest.mark.parametrize("content", ["{not json", '{"model": 42}'])
def test_unreadable_settings_fall_back_to_defaults(tmp_path: Path, content: str) -> None:
    (tmp_path / "settings.json").write_text(content, encoding="utf-8")
    assert load_settings(tmp_path) == Settings()


def test_key_from_keychain_first(
    clean_environment: dict[str, str | None], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-env")
    clean_environment["key"] = "sk-keychain"
    assert resolve_api_key() == ("sk-keychain", "keychain")


def test_key_from_environment_otherwise(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-env")
    assert resolve_api_key() == ("sk-env", "environment")


def test_no_key_anywhere() -> None:
    assert resolve_api_key() == (None, None)


def test_model_from_settings_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-env")
    assert resolve_model(tmp_path) == "claude-env"
    save_settings(tmp_path, Settings(model="claude-saved"))
    assert resolve_model(tmp_path) == "claude-saved"


def test_make_llm_uses_the_resolved_settings(
    tmp_path: Path, clean_environment: dict[str, str | None]
) -> None:
    clean_environment["key"] = "sk-keychain"
    save_settings(tmp_path, Settings(model="claude-saved"))
    llm = make_llm(tmp_path)
    assert isinstance(llm, AnthropicClient)
    assert llm.model == "claude-saved"
    assert llm.sdk.api_key == "sk-keychain"


def test_make_llm_explains_what_is_missing(
    tmp_path: Path, clean_environment: dict[str, str | None]
) -> None:
    with pytest.raises(LLMConfigError, match="API key"):
        make_llm(tmp_path)
    clean_environment["key"] = "sk-keychain"
    with pytest.raises(LLMConfigError, match="model"):
        make_llm(tmp_path)


def test_list_models_with_a_good_key() -> None:
    sdk = FakeSdk()
    assert list_models("sk-good", sdk) == [ModelChoice(id="claude-new", display_name="Claude New")]
    assert sdk.keys == ["sk-good"]  # the key being checked, not one from settings


def test_rejected_key() -> None:
    response = httpx2.Response(401, request=REQUEST)
    error = anthropic.AuthenticationError("invalid x-api-key", response=response, body=None)
    with pytest.raises(InvalidKeyError):
        list_models("sk-bad", FakeSdk(error))


def test_anthropic_unreachable() -> None:
    with pytest.raises(AnthropicUnreachableError):
        list_models("sk-any", FakeSdk(anthropic.APIConnectionError(request=REQUEST)))


def test_updating_one_setting_keeps_the_others(tmp_path: Path) -> None:
    update_settings(tmp_path, fit_threshold=70)
    update_settings(tmp_path, model="claude-saved")
    assert load_settings(tmp_path) == Settings(model="claude-saved", fit_threshold=70)

"""The user's settings: which model to use (settings.json) and the API key (the keychain).

Each setting is looked up in what the user saved first, then in the environment / .env,
so the CLI and Docker keep working without the desktop app, and the CLI can use a key
the app saved.
"""

import json
import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

from applybot.llm.client import AnthropicClient, LLMConfigError
from applybot.service.keychain import load_api_key

log = logging.getLogger(__name__)

SETTINGS_FILE = "settings.json"
KeySource = Literal["keychain", "environment"]


class Settings(BaseModel):
    """What's kept in settings.json. Nothing secret: the key lives in the keychain."""

    model: str | None = None
    # The inbox's fit threshold, as last used. Good fits scored 58-83 in calibration.
    fit_threshold: int = Field(default=55, ge=0, le=100)


class ModelChoice(BaseModel):
    id: str
    display_name: str


class InvalidKeyError(ValueError):
    """Anthropic rejected the API key."""


class AnthropicUnreachableError(RuntimeError):
    """Anthropic couldn't be reached to check the key."""


def load_settings(folder: Path) -> Settings:
    """The saved settings, or the defaults if there's no file or it can't be read."""
    path = folder / SETTINGS_FILE
    if not path.exists():
        return Settings()
    try:
        return Settings.model_validate_json(path.read_text(encoding="utf-8"))
    except (ValidationError, OSError) as error:
        log.warning("Ignoring unreadable %s: %s", path, error)
        return Settings()


def save_settings(folder: Path, settings: Settings) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps(settings.model_dump(), indent=2)
    (folder / SETTINGS_FILE).write_text(text, encoding="utf-8")


def update_settings(folder: Path, **fields: Any) -> None:
    """Change some settings and keep the others."""
    save_settings(folder, load_settings(folder).model_copy(update=fields))


def resolve_api_key() -> tuple[str | None, KeySource | None]:
    """The key to use and where it came from: the keychain first, then the environment."""
    stored = load_api_key()
    if stored:
        return stored, "keychain"
    load_dotenv()  # read .env if present; real environment variables win
    from_env = os.environ.get("ANTHROPIC_API_KEY")
    return (from_env, "environment") if from_env else (None, None)


def resolve_model(folder: Path) -> str | None:
    """The model to use: the saved setting first, then ANTHROPIC_MODEL."""
    load_dotenv()
    return load_settings(folder).model or os.environ.get("ANTHROPIC_MODEL") or None


def make_llm(folder: Path) -> AnthropicClient:
    """The LLM client, configured from the saved settings or the environment."""
    key, _ = resolve_api_key()
    if not key:
        raise LLMConfigError(
            "No Anthropic API key: add one in the settings, or set ANTHROPIC_API_KEY."
        )
    model = resolve_model(folder)
    if not model:
        raise LLMConfigError("No model chosen: pick one in the settings, or set ANTHROPIC_MODEL.")
    return AnthropicClient(api_key=key, model=model)


SdkFactory = Callable[..., Any]  # anthropic.Anthropic, or a fake in tests


def list_models(key: str, sdk_factory: SdkFactory = anthropic.Anthropic) -> list[ModelChoice]:
    """The models this key can use (newest first). Also how a new key is checked.

    Listing models is free, so it's a cheap way to find out if a key works before
    saving it.
    """
    try:
        page = sdk_factory(api_key=key).models.list(limit=100)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
        raise InvalidKeyError("Anthropic rejected this API key.") from error
    except (anthropic.APIConnectionError, anthropic.APITimeoutError) as error:
        raise AnthropicUnreachableError(
            "Couldn't reach Anthropic to check the key. Check your connection."
        ) from error
    return [
        ModelChoice(id=model.id, display_name=model.display_name)
        for model in page.data
        if model.lifecycle == "active"
    ]

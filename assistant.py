"""AI assistant orchestration for Gemini, Groq, and the offline knowledge base."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Mapping

from gemini_client import GEMINI_MODEL, GeminiError, ask_gemini
from groq_client import GROQ_MODEL, GroqError, ask_groq
from knowledge import local_answer

SECRET_NAMES = ("gemini_api_key", "GEMINI_API_KEY", "google_api_key")
ENV_NAMES = ("GEMINI_API_KEY", "GOOGLE_API_KEY")


@dataclass
class AssistantReply:
    text: str
    source: str            # "gemini", "groq", or "offline"
    model: str | None = None
    warning: str | None = None


def get_api_key(secrets: Mapping[str, Any] | None = None, override: str = "") -> str | None:
    """Key priority: pasted in the app > environment variable > .streamlit/secrets.toml."""
    if override and override.strip():
        return override.strip()
    for name in ENV_NAMES:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    if secrets is not None:
        for name in SECRET_NAMES:
            try:
                value = str(secrets.get(name, "") or "").strip()
            except Exception:
                value = ""
            if value and not value.startswith("replace-with"):
                return value
    return None


def get_model_name(secrets: Mapping[str, Any] | None = None) -> str:
    name = os.environ.get("GEMINI_MODEL", "").strip()
    if not name and secrets is not None:
        try:
            name = str(secrets.get("gemini_model", "") or "").strip()
        except Exception:
            name = ""
    return name or GEMINI_MODEL


def get_provider_api_key(provider: str, secrets: Mapping[str, Any] | None = None,
                         override: str = "") -> str | None:
    """Return a provider key, prioritizing the session-only override."""
    if provider == "groq":
        env_names = ("GROQ_API_KEY",)
        secret_names = ("groq_api_key", "GROQ_API_KEY")
    elif provider == "gemini":
        env_names = ENV_NAMES
        secret_names = SECRET_NAMES
    else:
        raise ValueError(f"Unsupported AI provider: {provider}")
    if override and override.strip():
        return override.strip()
    for name in env_names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    if secrets is not None:
        for name in secret_names:
            try:
                value = str(secrets.get(name, "") or "").strip()
            except Exception:
                value = ""
            if value and not value.startswith("replace-with"):
                return value
    return None


def get_provider_model(provider: str, secrets: Mapping[str, Any] | None = None) -> str:
    if provider == "groq":
        name = os.environ.get("GROQ_MODEL", "").strip()
        if not name and secrets is not None:
            try:
                name = str(secrets.get("groq_model", "") or "").strip()
            except Exception:
                name = ""
        return name or GROQ_MODEL
    if provider == "gemini":
        return get_model_name(secrets)
    raise ValueError(f"Unsupported AI provider: {provider}")


def ask(history: list[dict[str, Any]], question: str, *, api_key: str | None, model: str | None = None,
        image_data: bytes | None = None, image_mime: str | None = None, context: str | None = None,
        scan: str | None = None, provider: str = "gemini") -> AssistantReply:
    """Always returns a reply from the selected provider, or an offline answer with a clear reason why."""
    if provider not in {"gemini", "groq"}:
        raise ValueError(f"Unsupported AI provider: {provider}")
    provider_name = "Gemini" if provider == "gemini" else "Groq"
    if not api_key:
        text = local_answer(question, scan)
        warning = f"No {provider_name} API key found, so this is an offline answer."
        if image_data:
            warning += f" Photos can only be analysed with a {provider_name} key."
        return AssistantReply(text, "offline", None, warning)

    full_context = " ".join(c for c in (context, f"Latest leaf scan in this app: {scan}." if scan else None) if c) or None
    try:
        if provider == "groq":
            text, used = ask_groq(api_key, history, question, image_data, image_mime, full_context, model)
        else:
            text, used = ask_gemini(api_key, history, question, image_data, image_mime, full_context, model)
        return AssistantReply(text, provider, used)
    except (GeminiError, GroqError, ValueError) as exc:
        return AssistantReply(local_answer(question, scan), "offline", None,
                              f"{provider_name} could not answer: {exc} Showing an offline answer instead.")


def test_connection(api_key: str | None, model: str | None = None, provider: str = "gemini") -> tuple[bool, str]:
    """Used by the 'Test connection' button so problems are visible instead of silent."""
    if not api_key:
        env_name = "GROQ_API_KEY" if provider == "groq" else "GEMINI_API_KEY"
        secret_name = "groq_api_key" if provider == "groq" else "gemini_api_key"
        return False, (f"No API key found. Paste one in the box, set {env_name}, or add "
                       f"{secret_name} to .streamlit/secrets.toml.")
    try:
        if provider == "groq":
            text, used = ask_groq(api_key, [], "Reply with the single word: ready", model=model)
        elif provider == "gemini":
            text, used = ask_gemini(api_key, [], "Reply with the single word: ready", model=model)
        else:
            raise ValueError(f"Unsupported AI provider: {provider}")
        return True, f"Connected to {used}. Reply: {text[:60]}"
    except (GeminiError, GroqError, ValueError) as exc:
        return False, str(exc)

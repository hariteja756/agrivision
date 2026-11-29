"""Helpers shared by all pages."""
from __future__ import annotations

from typing import Any

import streamlit as st

import assistant


def current_farmer() -> dict[str, Any]:
    return st.session_state["farmer"]


def rupees(amount: float) -> str:
    return f"₹{amount:,.0f}" if float(amount).is_integer() else f"₹{amount:,.2f}"


def show_image(data: Any, caption: str | None = None) -> None:
    """Display an image across Streamlit versions (the 'stretch' API changed over time)."""
    for kwargs in ({"width": "stretch"}, {"use_container_width": True}, {}):
        try:
            st.image(data, caption=caption, **kwargs)
            return
        except Exception:
            continue


def set_flash(kind: str, message: str) -> None:
    st.session_state["_flash"] = (kind, message)


def show_flash() -> None:
    flash = st.session_state.pop("_flash", None)
    if flash:
        kind, message = flash
        {"success": st.success, "error": st.error, "warning": st.warning}.get(kind, st.info)(message)


def secrets_mapping() -> Any:
    """st.secrets raises if no secrets.toml exists; treat that as 'no secrets'."""
    try:
        return st.secrets
    except Exception:
        return None


def api_key(provider: str | None = None) -> str | None:
    provider = provider or ai_provider()
    pasted_key = st.session_state.get(f"pasted_{provider}_api_key", "")
    if provider == "gemini":
        pasted_key = st.session_state.get("pasted_api_key", pasted_key)
    return assistant.get_provider_api_key(provider, secrets_mapping(), pasted_key)


def ai_provider() -> str:
    selected = str(st.session_state.get("assistant_provider", "")).lower()
    if selected in {"gemini", "groq"}:
        return selected
    if assistant.get_provider_api_key("groq", secrets_mapping()):
        return "groq"
    return "gemini"


def model_name(provider: str | None = None) -> str:
    return assistant.get_provider_model(provider or ai_provider(), secrets_mapping())

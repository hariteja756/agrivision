"""Reusable chat box (used by the Farm Assistant and the Insurance Assistant pages)."""
from __future__ import annotations

import streamlit as st

import assistant
from gemini_client import read_uploaded_image
from views.common import ai_provider, api_key, model_name, show_image


def render_chat(key: str, *, context: str | None, placeholder: str, suggestions: list[str],
                allow_photo: bool = True, empty_hint: str = "", provider: str | None = None) -> None:
    provider = provider or ai_provider()
    state_key, counter_key = f"chat_{key}", f"chat_{key}_uploader"
    st.session_state.setdefault(state_key, [])
    st.session_state.setdefault(counter_key, 0)
    history: list[dict] = st.session_state[state_key]

    if not history and empty_hint:
        st.caption(empty_hint)

    for message in history:
        with st.chat_message(message["role"]):
            if message.get("image_data"):
                show_image(message["image_data"], message.get("image_name"))
            st.markdown(message["content"])
            if message.get("warning"):
                st.caption(f"⚠️ {message['warning']}")
            elif message.get("source") in {"gemini", "groq"}:
                provider_name = "Gemini" if message["source"] == "gemini" else "Groq"
                st.caption(f"✨ {provider_name} · {message.get('model', '')}")

    upload = None
    if allow_photo:
        upload = st.file_uploader("📷 Attach a photo (optional)", type=["jpg", "jpeg", "png", "webp"],
                                  key=f"{state_key}_photo_{st.session_state[counter_key]}")

    if suggestions:
        st.caption("Quick questions")
        cols = st.columns(len(suggestions))
        for i, (col, text) in enumerate(zip(cols, suggestions)):
            if col.button(text, key=f"{state_key}_sugg_{i}"):
                st.session_state[f"{state_key}_queued"] = text

    typed = st.chat_input(placeholder, key=f"{state_key}_input")
    prompt = typed or st.session_state.pop(f"{state_key}_queued", None)

    left, right = st.columns(2)
    if history and left.button("🗑️ Clear chat", key=f"{state_key}_clear"):
        st.session_state[state_key] = []
        st.rerun()

    if not prompt:
        return

    image_bytes = image_mime = image_name = None
    if upload is not None:
        try:
            image_bytes, image_mime = read_uploaded_image(upload.getvalue())
            image_name = upload.name
        except ValueError as exc:
            st.error(str(exc))
            return

    user_message = {"role": "user", "content": prompt, "image_data": image_bytes, "image_name": image_name}
    with st.chat_message("user"):
        if image_bytes:
            show_image(image_bytes, image_name)
        st.markdown(prompt)

    prior = [{"role": m["role"], "content": m["content"]} for m in history]
    with st.chat_message("assistant"):
        with st.spinner("AgriMitra is thinking..."):
            reply = assistant.ask(prior, prompt, api_key=api_key(provider), model=model_name(provider),
                                  image_data=image_bytes, image_mime=image_mime, context=context,
                                  scan=st.session_state.get("scan"), provider=provider)
        st.markdown(reply.text)
        if reply.warning:
            st.caption(f"⚠️ {reply.warning}")
        elif reply.source in {"gemini", "groq"}:
            provider_name = "Gemini" if reply.source == "gemini" else "Groq"
            st.caption(f"✨ {provider_name} · {reply.model}")

    history.append(user_message)
    history.append({"role": "assistant", "content": reply.text, "source": reply.source,
                    "model": reply.model, "warning": reply.warning})
    st.session_state[state_key] = history[-40:]
    if upload is not None:
        st.session_state[counter_key] += 1
        st.rerun()

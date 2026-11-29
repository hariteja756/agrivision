"""General-purpose Groq chat with optional photo support."""
from __future__ import annotations

import streamlit as st

from views.chat import render_chat


def render() -> None:
    st.header("🤖 Agri Mitra")
    st.caption("Ask anything, or attach a photo.")
    render_chat(
        "farm",
        context=None,
        placeholder="Ask anything...",
        suggestions=[],
        provider="groq",
        empty_hint="Type a question to get started.",
    )

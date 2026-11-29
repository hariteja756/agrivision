"""Leaf Doctor page."""
from __future__ import annotations

import streamlit as st
from PIL import Image, UnidentifiedImageError

import crop_model
import leaf_model
from views.common import show_image


@st.cache_resource(show_spinner="Loading leaf model...")
def _model():
    return leaf_model.load_leaf_model()


def render() -> None:
    st.header("🍃 Leaf Doctor")
    st.caption("Upload a clear leaf photo to review its likely condition and care.")
    left, right = st.columns(2, gap="large")
    with left:
        crop = st.selectbox("1. Select the crop", crop_model.CROP_NAMES, format_func=str.title, key="leaf_crop")
        uploaded = st.file_uploader("2. Upload a clear photo of one leaf", type=["jpg", "jpeg", "png"], key="leaf_photo")
        if uploaded is not None:
            try:
                image = Image.open(uploaded).convert("RGB")
            except (UnidentifiedImageError, OSError):
                st.error("Please upload a valid JPG or PNG image.")
                return
            show_image(image, "Uploaded leaf photo")

    with right:
        if uploaded is None:
            st.info("Upload a leaf photo to receive a health and fertilizer recommendation.")
            return
        with st.spinner("Analyzing leaf color and texture..."):
            result = leaf_model.analyze_leaf(_model(), image, crop)
        if not result["ok"]:
            st.warning(result["message"])
            return
        label, pct = result["condition"], result["confidence"] * 100
        (st.success if result["healthy"] else st.error)(f"**Likely condition:** {label} ({pct:.0f}% confidence)")
        st.markdown("### Recommended action")
        st.markdown(f"**Treatment:** {result['treatment']}")
        st.markdown(f"**Fertilizer:** {result['fertilizer']}")
        if result.get("crop_note"):
            st.markdown(f"**For {crop.title()}:** {result['crop_note']}")
        others = [(n, p) for n, p in result["top"][1:] if p >= 0.05]
        if others:
            st.markdown("### Other likely conditions")
            for name, p in others:
                st.progress(min(max(p, 0.0), 1.0), text=f"{name}: {p * 100:.0f}%")
        st.caption("This is decision support, not a certified diagnosis. Severe or spreading problems should be "
                   "checked by a local agriculture officer. Ask the Farm Assistant with a photo for a second opinion.")
        st.session_state["scan"] = f"{crop.title()} leaf looks like {label} ({pct:.0f}% confidence); suggested fertilizer: {result['fertilizer']}"

"""Crop Planner page: weather + soil -> best crops."""
from __future__ import annotations

import requests
import streamlit as st

import crop_model


@st.cache_resource(show_spinner="Preparing the crop model (first run only)...")
def _model():
    return crop_model.load_crop_model()


def render() -> None:
    st.header("🌾 Crop Planner")
    st.caption("Combine live local weather and your soil conditions to compare crop suitability.")
    location = st.text_input("Indian district / city", "Warangal", key="crop_location")
    c1, c2, c3 = st.columns(3)
    nitrogen = c1.slider("Nitrogen (N)", 0, 140, 50, key="crop_n")
    phosphorus = c2.slider("Phosphorus (P)", 5, 145, 50, key="crop_p")
    potassium = c3.slider("Potassium (K)", 5, 205, 50, key="crop_k")
    c4, c5, c6 = st.columns(3)
    soil_ph = c4.slider("Soil pH", 3.5, 9.5, 6.5, 0.1, key="crop_ph")
    soil = c5.selectbox("Indian soil type", crop_model.SOIL_TYPES, key="crop_soil")
    season = c6.selectbox("Crop season", ["Not sure"] + crop_model.SEASONS, key="crop_season")

    if not st.button("Predict best crops", type="primary", key="crop_go"):
        st.info("Enter your details and press **Predict best crops**.")
        return
    try:
        with st.spinner("Fetching live weather..."):
            weather = crop_model.get_weather(location)
        with st.spinner("Comparing crops..."):
            values = [nitrogen, phosphorus, potassium, weather["temperature"], weather["humidity"],
                      soil_ph, weather["rain_30"]]
            picks = crop_model.recommend(_model(), soil, None if season == "Not sure" else season, values)
    except ValueError as exc:
        st.error(str(exc))
        return
    except requests.RequestException:
        st.error("Weather service is unavailable. Check your internet connection and try again.")
        return
    except Exception as exc:  # keep the app alive whatever happens
        st.error(f"Could not complete crop prediction: {exc}")
        return

    st.subheader(weather["place"])
    m1, m2, m3 = st.columns(3)
    m1.metric("Temperature", f"{weather['temperature']:.1f} °C")
    m2.metric("Humidity", f"{weather['humidity']:.0f} %")
    m3.metric("30-day rainfall", f"{weather['rain_30']:.0f} mm")
    st.caption(f"Next 7-day forecast rainfall: {weather['rain_7']:.0f} mm")

    st.markdown("### Top crop predictions")
    for rank, pick in enumerate(picks, start=1):
        with st.container(border=True):
            st.markdown(f"#### {rank}. {pick['icon']} {pick['crop'].title()}: {pick['score'] * 100:.0f}% match")
            st.markdown(f"**Growing season:** {' / '.join(pick['seasons'])}")
            st.markdown(f"**Suggested fertilizer:** {pick['fertilizer']}")
            for note in pick["fit"]:
                st.markdown(f"- {note}")
    st.caption("Model: Random Forest trained on agronomic crop profiles (soil nutrients, pH, season, soil type and weather). "
               "Treat it as guidance and confirm with a soil test and your local agriculture officer.")

"""Crop planner: crop profiles, a compact Random Forest recommender and live weather lookup.

The model is trained from the agronomic crop profiles below the first time it is needed and cached
as models/crop_model_v2.joblib (a few MB). The old multi-gigabyte crop_model.joblib is no longer used.
All numbers are general guidance. Always confirm with a soil test and your local agriculture officer.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import joblib
import numpy as np
import requests
from sklearn.ensemble import RandomForestClassifier

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "crop_model_v2.joblib"
MODEL_VERSION = 2

SEASONS = ["Kharif", "Rabi", "Zaid", "Perennial"]
SOIL_TYPES = ["Alluvial", "Black (Vertisol)", "Red", "Laterite", "Arid / Desert", "Mountain"]
FEATURES = ["Nitrogen (N)", "Phosphorus (P)", "Potassium (K)", "Temperature", "Humidity", "Soil pH", "30-day rainfall"]
UNITS = ["kg/ha", "kg/ha", "kg/ha", "°C", "%", "", "mm"]
BOUNDS = [(0, 140), (5, 145), (5, 205), (5, 45), (10, 100), (3.5, 9.5), (0, 400)]

A, B, R, L, D, M = SOIL_TYPES
K_, R_, Z_, P_ = SEASONS


def _crop(icon, seasons, soils, n, p, k, t, h, ph, rain, fert):
    return {"icon": icon, "seasons": seasons, "soils": soils,
            "ranges": [n, p, k, t, h, ph, rain], "fertilizer": fert}


CROPS: dict[str, dict[str, Any]] = {
    "rice": _crop("🌾", [K_], [A, B, L, R], (60, 100), (35, 60), (35, 45), (20, 30), (70, 90), (5.5, 7.0), (150, 300),
                  "Common guideline: 120-150 kg N/ha, 60 kg P2O5/ha and 40 kg K2O/ha in splits. Follow soil-test recommendations."),
    "wheat": _crop("🌾", [R_], [A, B, R], (80, 120), (40, 60), (30, 45), (12, 25), (40, 70), (6.0, 7.5), (30, 100),
                   "Use about 120 kg N/ha, 60 kg P2O5/ha and 40 kg K2O/ha in recommended splits."),
    "maize": _crop("🌽", [K_, R_, Z_], [A, R, B], (60, 100), (35, 60), (15, 30), (18, 30), (55, 75), (5.8, 7.0), (60, 130),
                   "Use 120 kg N/ha in three splits, 60 kg P2O5/ha and 40 kg K2O/ha."),
    "bajra": _crop("🌾", [K_], [D, R, A], (40, 60), (20, 40), (20, 30), (25, 35), (40, 65), (6.0, 8.0), (30, 90),
                   "Use 40-60 kg N/ha, 30-40 kg P2O5/ha and 20-30 kg K2O/ha."),
    "jowar": _crop("🌾", [K_, R_], [B, R, A], (60, 90), (30, 45), (30, 40), (25, 32), (45, 70), (6.0, 7.8), (40, 100),
                   "Use 80 kg N/ha, 40 kg P2O5/ha and 40 kg K2O/ha."),
    "ragi": _crop("🌾", [K_], [R, L, M], (40, 60), (25, 40), (20, 30), (22, 30), (50, 75), (5.0, 7.0), (40, 110),
                  "Use 50 kg N/ha, 40 kg P2O5/ha and 25 kg K2O/ha with FYM."),
    "barley": _crop("🌾", [R_], [A, D, M], (50, 70), (25, 40), (20, 30), (12, 22), (40, 65), (6.0, 8.0), (25, 80),
                    "Use 60 kg N/ha, 30 kg P2O5/ha and 20 kg K2O/ha."),
    "cotton": _crop("☁️", [K_], [B, A, R], (100, 140), (40, 60), (15, 30), (22, 32), (55, 85), (6.0, 8.0), (60, 130),
                    "Use 80-120 kg N/ha, 60 kg P2O5/ha and 60 kg K2O/ha according to soil test."),
    "sugarcane": _crop("🎋", [P_], [A, B], (80, 130), (40, 70), (60, 100), (22, 34), (65, 85), (6.0, 8.0), (100, 250),
                       "Use 200-250 kg N/ha, 60-80 kg P2O5/ha and 60-80 kg K2O/ha in splits."),
    "soybean": _crop("🫘", [K_], [B, A, R], (20, 40), (45, 70), (30, 50), (22, 30), (60, 85), (6.0, 7.0), (80, 180),
                     "Use 20-30 kg N/ha and 60-80 kg P2O5/ha; inoculate seed with rhizobium."),
    "groundnut": _crop("🥜", [K_, R_, Z_], [R, L, A, D], (15, 40), (35, 60), (30, 50), (24, 32), (50, 75), (5.8, 7.0), (50, 110),
                       "Use 20-25 kg N/ha, 40-60 kg P2O5/ha and gypsum for pod development."),
    "mustard": _crop("🌼", [R_], [A, D, B], (50, 80), (30, 50), (30, 50), (12, 25), (40, 65), (6.0, 7.8), (25, 70),
                     "Use 60-90 kg N/ha, 40 kg P2O5/ha and 40 kg K2O/ha."),
    "sunflower": _crop("🌻", [R_, Z_, K_], [B, R, A], (40, 70), (40, 60), (30, 50), (20, 30), (45, 70), (6.0, 7.5), (40, 100),
                       "Use 60 kg N/ha, 60 kg P2O5/ha and 40 kg K2O/ha."),
    "chickpea": _crop("🫘", [R_], [B, A, R, D], (20, 50), (55, 80), (70, 90), (17, 26), (30, 60), (6.0, 8.0), (30, 80),
                      "Use 20-30 kg N/ha and 40-60 kg P2O5/ha; rhizobium seed treatment helps."),
    "pigeonpea": _crop("🫘", [K_], [R, B, A], (15, 40), (45, 70), (15, 35), (20, 32), (50, 75), (5.5, 7.5), (60, 150),
                       "Use 20 kg N/ha and 50-60 kg P2O5/ha at sowing."),
    "mungbean": _crop("🫘", [K_, Z_], [A, R, B], (15, 40), (35, 60), (15, 30), (25, 33), (55, 80), (6.0, 7.5), (40, 100),
                      "Use 20 kg N/ha and 40-60 kg P2O5/ha; inoculate with rhizobium."),
    "blackgram": _crop("🫘", [K_], [A, B, R], (20, 50), (55, 80), (15, 30), (25, 32), (60, 80), (6.0, 7.5), (60, 120),
                       "Use 20 kg N/ha and 40-60 kg P2O5/ha."),
    "lentil": _crop("🫘", [R_], [A, B], (10, 40), (55, 80), (15, 30), (12, 24), (40, 65), (6.0, 7.5), (30, 80),
                    "Use 20 kg N/ha and 40-50 kg P2O5/ha; rhizobium seed treatment helps."),
    "potato": _crop("🥔", [R_], [A, M, R], (90, 130), (50, 80), (100, 150), (12, 22), (60, 85), (5.0, 6.5), (40, 120),
                    "Use 150-180 kg N/ha, 60-80 kg P2O5/ha and 120-150 kg K2O/ha."),
    "tomato": _crop("🍅", [R_, K_, Z_], [A, R, B, L], (70, 110), (40, 70), (60, 100), (18, 30), (50, 75), (6.0, 7.0), (40, 110),
                    "Use balanced NPK in splits, including potassium during fruiting and calcium if deficient."),
    "onion": _crop("🧅", [R_, K_], [A, B, R], (60, 100), (30, 60), (60, 100), (13, 28), (50, 70), (6.0, 7.5), (25, 80),
                   "Use 100 kg N/ha, 50 kg P2O5/ha and 100 kg K2O/ha in split applications."),
    "banana": _crop("🍌", [P_], [A, B, L, R], (80, 120), (60, 100), (150, 200), (24, 32), (75, 90), (6.0, 7.5), (120, 250),
                    "Use regular monthly NPK splits; banana is highly potassium-demanding."),
    "mango": _crop("🥭", [P_], [A, R, L, B], (30, 60), (20, 40), (25, 60), (24, 34), (45, 70), (5.5, 7.5), (50, 200),
                   "Use age-wise NPK doses from soil test; increase potassium before fruiting."),
    "pomegranate": _crop("🍎", [P_], [R, B, D, A], (30, 60), (20, 40), (30, 60), (25, 36), (35, 60), (6.5, 7.8), (30, 100),
                         "Apply split NPK according to tree age, crop stage and soil test."),
    "grapes": _crop("🍇", [P_], [B, R, A], (40, 80), (40, 100), (80, 150), (15, 35), (50, 75), (6.0, 7.5), (30, 100),
                    "Use balanced NPK with potassium and magnesium; avoid excess nitrogen."),
    "apple": _crop("🍎", [P_], [M], (40, 80), (30, 60), (60, 120), (8, 22), (50, 80), (5.5, 6.8), (80, 200),
                   "Use balanced spring NPK and potassium during fruiting; apply boron only when deficient."),
    "orange": _crop("🍊", [P_], [R, A, M, L, B], (60, 100), (30, 50), (40, 80), (15, 32), (55, 85), (5.5, 7.5), (80, 200),
                    "Use soil-test-based balanced NPK and micronutrients."),
    "papaya": _crop("🍈", [P_], [A, R, L], (40, 70), (40, 70), (40, 70), (25, 34), (60, 85), (6.0, 7.0), (80, 200),
                    "Use regular NPK splits and sufficient potassium for fruit size."),
    "coconut": _crop("🥥", [P_], [L, A, R], (40, 80), (20, 50), (60, 120), (24, 32), (70, 90), (5.5, 7.5), (150, 300),
                     "Apply age-specific NPK and magnesium in a ring; adjust with soil test."),
    "turmeric": _crop("🟡", [K_], [R, A, L], (80, 120), (40, 70), (80, 130), (20, 32), (65, 85), (5.5, 7.5), (120, 250),
                      "Use 150 kg N/ha, 60 kg P2O5/ha and 108 kg K2O/ha in splits."),
    "jute": _crop("🌿", [K_], [A], (60, 100), (30, 50), (30, 50), (24, 35), (70, 90), (6.0, 7.5), (150, 300),
                  "Use 60 kg N/ha and 30 kg P2O5/ha; add potassium only if soil test requires."),
    "coffee": _crop("☕", [P_], [M, R, L], (80, 120), (15, 40), (20, 40), (18, 28), (60, 85), (5.0, 6.5), (120, 250),
                    "Use plantation-age NPK splits and magnesium/micronutrients only when deficient."),
}
CROP_NAMES = sorted(CROPS)


# --------------------------------------------------------------------------- #
# Model
# --------------------------------------------------------------------------- #
def _encode(values: list[float], season: str, soil: str) -> list[float]:
    return [*values, SEASONS.index(season), SOIL_TYPES.index(soil)]


def build_training_data(samples_per_crop: int = 500, seed: int = 42) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    rows, labels = [], []
    for crop, info in CROPS.items():
        for _ in range(samples_per_crop):
            values = []
            for (lo, hi), (blo, bhi) in zip(info["ranges"], BOUNDS):
                span = hi - lo
                v = rng.normal((lo + hi) / 2, span / 3.2)
                values.append(float(np.clip(v, max(blo, lo - 0.25 * span), min(bhi, hi + 0.25 * span))))
            season = info["seasons"][int(rng.integers(len(info["seasons"])))]
            soil = (info["soils"][int(rng.integers(len(info["soils"])))] if rng.random() < 0.85
                    else SOIL_TYPES[int(rng.integers(len(SOIL_TYPES)))])
            rows.append(_encode(values, season, soil))
            labels.append(crop)
    return np.asarray(rows), np.asarray(labels)


def train_crop_model(save: bool = True) -> RandomForestClassifier:
    X, y = build_training_data()
    model = RandomForestClassifier(n_estimators=160, max_depth=18, min_samples_leaf=3,
                                   class_weight="balanced", random_state=42, n_jobs=-1)
    model.fit(X, y)
    if save:
        MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump({"version": MODEL_VERSION, "model": model}, MODEL_PATH, compress=3)
    return model


def load_crop_model() -> RandomForestClassifier:
    """Load the cached model; retrain automatically if it is missing or unreadable."""
    if MODEL_PATH.exists():
        try:
            payload = joblib.load(MODEL_PATH)
            if isinstance(payload, dict) and payload.get("version") == MODEL_VERSION:
                return payload["model"]
        except Exception:
            pass
    return train_crop_model(save=True)


def recommend(model: RandomForestClassifier, soil: str, season: str | None, values: list[float], top: int = 3) -> list[dict[str, Any]]:
    """values = [N, P, K, temperature, humidity, pH, rain30]. season=None means 'not sure'."""
    seasons = [season] if season else SEASONS
    X = np.asarray([_encode(values, s, soil) for s in seasons])
    proba = model.predict_proba(X).mean(axis=0)
    out = []
    for i in np.argsort(proba)[::-1][:top]:
        crop = str(model.classes_[i])
        out.append({"crop": crop, "score": float(proba[i]), **CROPS[crop], "fit": explain_fit(crop, values, soil, season)})
    return out


def explain_fit(crop: str, values: list[float], soil: str, season: str | None) -> list[str]:
    info, notes = CROPS[crop], []
    for name, unit, value, (lo, hi) in zip(FEATURES, UNITS, values, info["ranges"]):
        suffix = f" {unit}" if unit else ""
        if value < lo:
            notes.append(f"⬇️ {name} is below the usual {lo:g}-{hi:g}{suffix} (yours: {value:g})")
        elif value > hi:
            notes.append(f"⬆️ {name} is above the usual {lo:g}-{hi:g}{suffix} (yours: {value:g})")
    if soil not in info["soils"]:
        notes.append(f"⚠️ {soil} soil is not the usual choice for {crop}; it does best in {', '.join(info['soils'])}.")
    if season and season not in info["seasons"]:
        notes.append(f"⚠️ {crop.title()} is normally grown in {' / '.join(info['seasons'])}, not {season}.")
    if not notes:
        notes.append("✅ All your inputs sit inside this crop's usual range.")
    return notes


# --------------------------------------------------------------------------- #
# Weather (Open-Meteo, no API key needed)
# --------------------------------------------------------------------------- #
def get_weather(location: str) -> dict[str, Any]:
    query = (location or "").strip()
    if not query:
        raise ValueError("Enter your district or town.")
    geo = None
    for params in ({"name": query, "count": 1, "countryCode": "IN", "language": "en"},
                   {"name": query, "count": 1, "language": "en"}):
        resp = requests.get("https://geocoding-api.open-meteo.com/v1/search", params=params, timeout=12)
        resp.raise_for_status()
        results = resp.json().get("results")
        if results:
            geo = results[0]
            break
    if geo is None:
        raise ValueError(f"Location '{query}' was not found. Try the nearest town or district name.")
    resp = requests.get("https://api.open-meteo.com/v1/forecast", timeout=12, params={
        "latitude": geo["latitude"], "longitude": geo["longitude"],
        "current": "temperature_2m,relative_humidity_2m", "daily": "precipitation_sum",
        "past_days": 30, "forecast_days": 7})
    resp.raise_for_status()
    data = resp.json()
    daily = [x or 0 for x in data["daily"]["precipitation_sum"]]
    return {
        "place": ", ".join(p for p in (geo.get("name"), geo.get("admin1")) if p),
        "temperature": float(data["current"]["temperature_2m"]),
        "humidity": float(data["current"]["relative_humidity_2m"]),
        "rain_30": float(sum(daily[:-7])), "rain_7": float(sum(daily[-7:])),
        "lat": geo["latitude"], "lon": geo["longitude"],
    }

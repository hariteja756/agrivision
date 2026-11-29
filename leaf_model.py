"""Leaf Doctor logic: load the leaf classifier and map conditions to treatment + fertilizer advice."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
from PIL import Image
from sklearn.ensemble import RandomForestClassifier

from crop_model import CROPS
from leaf_validation import extract_leaf_features, is_likely_leaf

BASE_DIR = Path(__file__).resolve().parent
LEAF_MODEL = BASE_DIR / "models" / "leaf_model.joblib"
LEAF_CLASSES = ["Healthy", "Early Blight", "Late Blight", "Leaf Rust", "Leaf Spot",
                "Powdery Mildew", "Bacterial Spot", "Yellow Mosaic"]
try:  # keep the class list that the shipped model was built with
    LEAF_CLASSES = json.loads((BASE_DIR / "models" / "leaf_classes.json").read_text(encoding="utf-8"))
except (OSError, ValueError):
    pass

GUIDANCE = {
    "Healthy": ("No treatment needed.", "Continue balanced fertilization, watering and regular scouting."),
    "Early Blight": ("Remove damaged leaves and rotate fungicide use.",
                     "Reduce excess nitrogen and increase potassium; use label-approved fungicide."),
    "Late Blight": ("Remove infected tissue quickly and improve airflow.",
                    "Avoid overhead irrigation and reduce nitrogen; use label-approved fungicide."),
    "Leaf Rust": ("Remove heavily infected leaves and improve airflow.",
                  "Use balanced NPK and avoid high nitrogen; apply a label-approved fungicide if severe."),
    "Leaf Spot": ("Remove fallen leaves and avoid overhead watering.",
                  "Use balanced NPK and add potassium; apply preventive fungicide only where local guidance recommends."),
    "Powdery Mildew": ("Improve spacing and remove infected growth.",
                       "Avoid excess nitrogen; use sulfur or potassium bicarbonate where label permits."),
    "Bacterial Spot": ("Remove infected plant parts and sanitize tools.",
                       "Avoid excess nitrogen, use copper treatment only according to local label and resistance guidance."),
    "Yellow Mosaic": ("Remove severely infected plants and control whiteflies or aphids.",
                      "Maintain balanced nutrition and use virus-free or resistant varieties."),
}


def _synthetic_leaf_training(seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    """Fallback training data in the 6-feature space used by leaf_validation.extract_leaf_features."""
    rng = np.random.default_rng(seed)
    # green, yellow, pale, brown, texture, brightness  (low, high) per class
    spec = {
        "Healthy": [(0.55, 0.95), (0, 0.05), (0, 0.05), (0, 0.05), (0.1, 0.4), (0.25, 0.55)],
        "Early Blight": [(0.30, 0.65), (0, 0.10), (0, 0.08), (0.12, 0.35), (0.15, 0.5), (0.25, 0.5)],
        "Late Blight": [(0.25, 0.55), (0, 0.08), (0.05, 0.2), (0.15, 0.40), (0.15, 0.5), (0.2, 0.45)],
        "Leaf Rust": [(0.30, 0.65), (0.08, 0.30), (0, 0.08), (0.05, 0.2), (0.15, 0.5), (0.3, 0.55)],
        "Leaf Spot": [(0.45, 0.80), (0, 0.08), (0, 0.08), (0.05, 0.18), (0.2, 0.55), (0.25, 0.5)],
        "Powdery Mildew": [(0.30, 0.65), (0, 0.05), (0.15, 0.45), (0, 0.06), (0.1, 0.4), (0.4, 0.7)],
        "Bacterial Spot": [(0.40, 0.75), (0.02, 0.12), (0, 0.08), (0.06, 0.2), (0.25, 0.6), (0.25, 0.5)],
        "Yellow Mosaic": [(0.15, 0.50), (0.25, 0.60), (0, 0.10), (0, 0.08), (0.1, 0.4), (0.35, 0.65)],
    }
    X, y = [], []
    for label, ranges in spec.items():
        for _ in range(400):
            X.append([rng.uniform(lo, hi) for lo, hi in ranges])
            y.append(label)
    return np.asarray(X), np.asarray(y)


def load_leaf_model() -> RandomForestClassifier:
    if LEAF_MODEL.exists():
        try:
            model = joblib.load(LEAF_MODEL)
            if getattr(model, "n_features_in_", None) == 6:
                return model
        except Exception:
            pass
    X, y = _synthetic_leaf_training()
    model = RandomForestClassifier(n_estimators=120, max_depth=14, random_state=7, n_jobs=-1).fit(X, y)
    try:
        LEAF_MODEL.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(model, LEAF_MODEL, compress=3)
    except OSError:
        pass
    return model


def analyze_leaf(model: RandomForestClassifier, image: Image.Image, crop: str | None = None) -> dict:
    """Returns {'ok': bool, 'message': str, 'top': [(label, prob)], 'condition', 'confidence', 'treatment', 'fertilizer'}."""
    if not is_likely_leaf(image):
        return {"ok": False, "message": "This photo does not look like a leaf. Upload a clear photo of one leaf."}
    proba = model.predict_proba(extract_leaf_features(image))[0]
    order = np.argsort(proba)[::-1]
    top = [(str(model.classes_[i]), float(proba[i])) for i in order[:3]]
    condition, confidence = top[0]
    treatment, fertilizer = GUIDANCE.get(condition, ("Consult a local agriculture officer.", "Follow a soil test."))
    crop_note = CROPS.get((crop or "").lower(), {}).get("fertilizer")
    return {"ok": True, "message": "", "top": top, "condition": condition, "confidence": confidence,
            "treatment": treatment, "fertilizer": fertilizer, "crop_note": crop_note, "healthy": condition == "Healthy"}

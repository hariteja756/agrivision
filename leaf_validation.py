import numpy as np
from PIL import Image, ImageOps


def extract_leaf_features(image: Image.Image) -> np.ndarray:
    image = ImageOps.fit(image.convert("RGB"), (224, 224))
    array = np.asarray(image).astype(np.float32) / 255.0
    r, g, b = array[:, :, 0], array[:, :, 1], array[:, :, 2]

    green_mask = (g > r * 1.05) & (g > b * 1.05)
    yellow_mask = (r > 0.5) & (g > 0.45) & (r > b * 1.3) & (g > b * 1.2)
    pale_mask = np.mean(array, axis=2) > 0.78
    brown_mask = (r > g * 1.05) & (g > b * 1.15) & (r < 0.75)
    brightness = np.mean(array)
    texture = np.std(array) + np.mean(np.abs(np.diff(g, axis=0))) + np.mean(np.abs(np.diff(g, axis=1)))

    return np.asarray([[
        green_mask.mean(),
        yellow_mask.mean(),
        pale_mask.mean(),
        brown_mask.mean(),
        np.clip(texture, 0, 1),
        np.clip(brightness, 0, 1),
    ]])


def is_likely_leaf(image: Image.Image) -> bool:
    """Best-effort screen for images without common leaf colors or texture."""
    green, yellow, _, brown, texture, _ = extract_leaf_features(image)[0]
    sample = ImageOps.fit(image.convert("RGB"), (224, 224))
    array = np.asarray(sample).astype(np.float32) / 255.0
    spatial_texture = np.mean(np.abs(np.diff(array, axis=0))) + np.mean(
        np.abs(np.diff(array, axis=1))
    )
    return bool(green + yellow + brown >= 0.12 and spatial_texture >= 0.008)

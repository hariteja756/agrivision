"""Re-train the compact crop recommender from the built-in crop profiles.

Usage:  python train_crop.py
The app does this automatically on first run, so you normally never need to.
"""
import crop_model

model = crop_model.train_crop_model(save=True)
print(f"Saved {crop_model.MODEL_PATH} ({crop_model.MODEL_PATH.stat().st_size / 1e6:.1f} MB)")
print("Crops:", ", ".join(crop_model.CROP_NAMES))

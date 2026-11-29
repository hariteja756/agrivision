# 🌿 AgriVision

Farmer assistant built with Python + Streamlit.

| Page | What it does |
|---|---|
| 🍃 Leaf Doctor | Select crop → upload leaf photo → condition, treatment, fertilizer |
| 🌾 Crop Planner | Live weather (Open-Meteo) + soil N, P, K, pH, soil type, season → top-3 crops (Random Forest) |
| 🤖 Farm Assistant | Gemini chat with photo upload; falls back to a built-in farming guide when offline or without a key |
| 🚜 Equipment Rental | Find, list and book tractors, harvesters, sprayers etc.; owners confirm or decline requests |
| 🛡️ Crop Insurance | PMFBY eligibility check, documents checklist, application steps, claim guide, premium calculator, Q&A chat |
| 👨‍🌾 Farmer Community | Post crop problems with up to 3 photos, reply, mark helpful, mark solved, optional AI suggestion |

## Open in VS Code (quick start)
**Easiest:** double-click `open_in_vscode.bat` (Windows) or run `./open_in_vscode.sh` (Mac/Linux), or open
`AgriVision.code-workspace` in VS Code. When VS Code asks *"Allow automatic tasks?"*, choose **Allow**: it creates the
virtual environment, installs the packages and starts the app, then open http://localhost:8501.
If you choose not to allow it, use `Terminal → Run Task → Setup and run AgriVision`.

**Manual steps:**
1. Install Python 3.10+ and VS Code with the **Python** extension.
2. `File → Open Folder…` and choose this `agrivision` folder.
3. Open the terminal (`Ctrl+``) and run:
   - Windows: `run.bat`
   - macOS / Linux: `./run.sh`

   Or manually: `python -m venv .venv`, activate it, `pip install -r requirements.txt`, `streamlit run app.py`.
4. Or press **F5** (choose *AgriVision (Streamlit)*) after selecting the `.venv` interpreter (`Ctrl+Shift+P → Python: Select Interpreter`).

The app opens at http://localhost:8501. Create an account on the Sign up tab (accounts from earlier versions still work).

## Turn on the Farm Assistant
Agri Mitra uses Groq for general-purpose answers and optional photo analysis. Create a key at
https://console.groq.com/keys, then set `GROQ_API_KEY` in your environment or add
`groq_api_key = "..."` to `.streamlit/secrets.toml`. The key is not entered in the app UI.
Optionally set `groq_model` in `secrets.toml` to choose another model.

## Notes
- `models/crop_model_v2.joblib` (about 10 MB) is built from `crop_model.py` and rebuilt automatically if missing.
  The old multi-gigabyte `models/crop_model.joblib` is no longer used, so you can delete it.
- The leaf model (`models/leaf_model.joblib`) classifies from colour/texture statistics of the photo. It is decision
  support, not a lab diagnosis. `extras/train_disease_cnn.py` is an optional CNN experiment that the app does not use.
- Equipment, community posts and accounts live in `data/farmers.sqlite3` (git-ignored). Back it up if it matters.
- Crop insurance content is general guidance for India (PMFBY). Crops covered, premium base, cut-off dates and even
  whether a state runs the scheme change by season; confirm on pmfby.gov.in, helpline 14447, or with your agriculture officer.

## Tests
`python -m unittest discover -s tests -v` (or the *Run tests* task in VS Code).

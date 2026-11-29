@echo off
REM Windows: double-click or run from the VS Code terminal.
cd /d "%~dp0"
if not exist .venv ( py -3 -m venv .venv || python -m venv .venv )
call .venv\Scripts\activate.bat
python -m pip install -q -r requirements.txt
python -m streamlit run app.py

@echo off
REM Double-click: opens this project in VS Code (needs the "code" command; the VS Code installer adds it).
cd /d "%~dp0"
where code >nul 2>nul
if errorlevel 1 (
  echo VS Code command "code" not found. Open VS Code, then File - Open Folder - choose this folder.
  pause
  exit /b 1
)
code "%~dp0AgriVision.code-workspace"

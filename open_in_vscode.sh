#!/usr/bin/env bash
# Opens this project in VS Code (macOS/Linux). Needs the "code" command on PATH.
cd "$(dirname "$0")"
if command -v code >/dev/null 2>&1; then code AgriVision.code-workspace
else echo 'Command "code" not found. In VS Code run: Shell Command: Install code command in PATH'; fi

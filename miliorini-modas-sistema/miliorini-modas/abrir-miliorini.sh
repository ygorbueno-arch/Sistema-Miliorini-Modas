#!/usr/bin/env bash
cd "$(dirname "$0")"
FILE="file://$(pwd)/index.html"
if command -v google-chrome >/dev/null 2>&1; then
  google-chrome --app="$FILE" >/dev/null 2>&1 &
elif command -v google-chrome-stable >/dev/null 2>&1; then
  google-chrome-stable --app="$FILE" >/dev/null 2>&1 &
elif command -v chromium-browser >/dev/null 2>&1; then
  chromium-browser --app="$FILE" >/dev/null 2>&1 &
elif command -v chromium >/dev/null 2>&1; then
  chromium --app="$FILE" >/dev/null 2>&1 &
elif command -v microsoft-edge >/dev/null 2>&1; then
  microsoft-edge --app="$FILE" >/dev/null 2>&1 &
elif command -v open >/dev/null 2>&1; then
  # macOS
  open -a "Google Chrome" --args --app="$FILE" 2>/dev/null || open index.html
else
  xdg-open index.html 2>/dev/null || open index.html
fi

#!/usr/bin/env bash
# Who makes macOS ask "Allow Python to find devices on local networks?" (nothing else runs yet)
set -x
export ANTHROPIC_API_KEY=sk-ant-fake-test-key ANTHROPIC_BASE_URL=http://127.0.0.1:9 CCMINI_NO_UPDATE_CHECK=1 CCMINI_LANG=en CCMINI_NO_QR=1
P="$RUNNER_TEMP/dialogs"; mkdir -p "$P" "$SHOTS"; cd "$P" && git init -q; CCM="$HOME/.local/bin/claude-code-mini"
try() { n=$1; shift; "$@" > "$P/$n.log" 2>&1 & p=$!; sleep 10; screencapture -x "$SHOTS/dialog-$n.png"; tail -5 "$P/$n.log"; kill $p; sleep 2; }
try 1-nothing sleep 20
try 2-app "$CCM" "$P" --gui --no-browser --port 0
try 3-app-host "$CCM" "$P" --gui --no-browser --port 0 --host 0.0.0.0
try 4-http-server python3 -m http.server 18181 --bind 127.0.0.1
osascript -e 'tell application "System Events" to get name of every process whose visible is true' & sleep 5
osascript -e 'tell application "System Events" to tell process "UserNotificationCenter" to click button "Allow" of window 1' & sleep 5
screencapture -x "$SHOTS/dialog-5-after-allow.png"; exit 0

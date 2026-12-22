#!/usr/bin/env bash
# Who makes macOS ask "Allow Python to find devices on local networks?" The first picture with the question tells.
set -x
export ANTHROPIC_API_KEY=sk-ant-fake-test-key ANTHROPIC_BASE_URL=http://127.0.0.1:9 CCMINI_NO_UPDATE_CHECK=1 CCMINI_LANG=en CCMINI_NO_QR=1
P="$RUNNER_TEMP/dialogs"; mkdir -p "$P" "$SHOTS"; cd "$P" && git init -q; CCM="$HOME/.local/bin/claude-code-mini"; VPY="$HOME/.local/share/claude-code-mini/venv/bin/python"
try() { n=$1; shift; PYTHONUNBUFFERED=1 "$@" > "$P/$n.log" 2>&1 & p=$!; sleep 10; screencapture -x "$SHOTS/dialog-$n.png"; head -c 900 "$P/$n.log"; kill $p; sleep 2; }
/sbin/ifconfig | grep "inet "
try 1-app-host "$CCM" "$P" --gui --no-browser --port 0 --host 0.0.0.0
PORT=18123; PYTHONUNBUFFERED=1 "$CCM" "$P" --gui --no-browser --port $PORT --host 0.0.0.0 > "$P/reach.log" 2>&1 & p=$!; sleep 8
curl -s -o /dev/null -w "from this Mac's own network address: %{http_code}\n" "$(grep -o "http://192[^ ]*" "$P/reach.log" | head -1)"; kill $p
try 2-udp-10 "$VPY" -c "import socket,time; s=socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(('10.255.255.255',1)); print(s.getsockname()); time.sleep(20)"
try 3-own-name "$VPY" -c "import socket,time; print(socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)); time.sleep(20)"
osascript -e 'tell application "System Events" to tell process "UserNotificationCenter" to click button "Allow" of window 1' & sleep 5
exit 0

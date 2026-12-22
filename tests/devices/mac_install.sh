#!/usr/bin/env bash
# A Mac user's day: install an older release, update, roll back, the app icon, a window in Terminal.app.
set -x
sw_vers; mkdir -p "$SHOTS"
CCM="$HOME/.local/bin/claude-code-mini"
export CCMINI_LANG=en
curl -fsSL https://raw.githubusercontent.com/imransetiadi/claude-code-mini/main/install.sh | CCMINI_REF=v1.6.1 bash </dev/null; echo "install exit $?"
"$CCM" --version
"$CCM" --doctor; echo "doctor exit $?"
"$CCM" --update; echo "update exit $?"; "$CCM" --version
"$CCM" --rollback; echo "rollback exit $?"; "$CCM" --version
"$CCM" --rollback; echo "rollback again exit $?"; "$CCM" --version
ls -la "$HOME/Applications"; plutil -lint "$HOME/Applications/Claude Code Mini.app/Contents/Info.plist"; codesign -dv "$HOME/Applications/Claude Code Mini.app" 2>&1 | head -5
grep -n "claude-code-mini" "$HOME/.zshrc" "$HOME/.bash_profile" "$HOME/.zprofile" 2>/dev/null
zsh -lic 'command -v claude-code-mini; claude-code-mini --version' </dev/null
# Terminal.app, the real one, with the fake API
OUTD="$RUNNER_TEMP/out-term"; mkdir -p "$OUTD/proj" "$OUTD/home"; (cd "$OUTD/proj" && git init -q && echo hi > a.txt)
python3 tests/fakeapi.py 18099 "$OUTD/api.log" & FAKE=$!
cat > "$OUTD/t.command" <<T
#!/bin/zsh
export HOME="$OUTD/home" ANTHROPIC_API_KEY=sk-ant-fake-test-key ANTHROPIC_BASE_URL=http://127.0.0.1:18099 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 CCMINI_NO_UPDATE_CHECK=1 CCMINI_LANG=en
printf '\e[8;34;110t'
exec "$CCM" "$OUTD/proj" --model haiku
T
chmod +x "$OUTD/t.command"; open -a Terminal "$OUTD/t.command"; sleep 14; screencapture -x "$SHOTS/terminal-1.png"; echo "screencapture exit $?"
osascript -e 'tell application "System Events" to keystroke "[[sh:python3 -c \"print(6*7)\"]]"' -e 'tell application "System Events" to key code 36' & OSA=$!
sleep 9; screencapture -x "$SHOTS/terminal-2.png"; kill $OSA 2>/dev/null
osascript -e 'tell application "Terminal" to get contents of front window' 2>&1 | head -40 & sleep 4
open "$HOME/Applications/Claude Code Mini.app"; echo "open app exit $?"; sleep 7; screencapture -x "$SHOTS/app-icon.png"
pkill -f "Claude Code Mini.app"; pkill -x Terminal; kill $FAKE
exit 0

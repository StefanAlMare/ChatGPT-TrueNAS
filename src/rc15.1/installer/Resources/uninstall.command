#!/bin/zsh
set -euo pipefail
setopt NULL_GLOB

DEST="/Applications/ChatGPT Drop.app"
TARGET_USER="${CHATGPT_DROP_TARGET_USER:-$(/usr/bin/stat -f '%Su' /dev/console)}"
TARGET_HOME="${CHATGPT_DROP_TARGET_HOME:-/Users/$TARGET_USER}"
TARGET_UID="${CHATGPT_DROP_TARGET_UID:-$(/usr/bin/id -u "$TARGET_USER")}"
DOMAIN="gui/$TARGET_UID"
SUPPORT="$TARGET_HOME/Library/Application Support/chatgpt-drop"
RUNTIME="$SUPPORT/runtime"
QA="$TARGET_HOME/Library/Services/Send to ChatGPT Drop.workflow"

echo "=== ChatGPT Drop RC11 — UNINSTALL ==="
[[ "$(uname -s)" == "Darwin" ]] || { echo "UNINSTALL_FAIL=MACOS_REQUIRED" >&2; exit 1; }
[[ "$EUID" -eq 0 ]] || { echo "UNINSTALL_FAIL=ADMIN_AUTHORIZATION_REQUIRED" >&2; exit 1; }
[[ -n "$TARGET_USER" && "$TARGET_USER" != "root" ]] || { echo "UNINSTALL_FAIL=TARGET_USER_INVALID" >&2; exit 1; }
echo "ADMIN_AUTHORIZATION=PASS"

for label in \
  com.stefanalmare.chatgpt-drop-app \
  com.stefanalmare.chatgpt-drop \
  com.stefanalmare.chatgpt-drop-menu; do
  /bin/launchctl bootout "$DOMAIN/$label" >/dev/null 2>&1 || true
done

for pattern in \
  'ChatGPT Drop.app/Contents/MacOS/ChatGPTDrop' \
  'Library/Application Support/chatgpt-drop/runtime/venv/bin/python' \
  'Library/Application Support/chatgpt-drop/runtime/chatgpt_drop.py' \
  'Library/Application Support/ChatGPT Drop/venv/bin/python' \
  'Library/Application Support/ChatGPT Drop/chatgpt_drop.py'; do
  /usr/bin/pkill -TERM -f "$pattern" >/dev/null 2>&1 || true
done
sleep 0.5
for pattern in \
  'ChatGPT Drop.app/Contents/MacOS/ChatGPTDrop' \
  'Library/Application Support/chatgpt-drop/runtime/venv/bin/python' \
  'Library/Application Support/chatgpt-drop/runtime/chatgpt_drop.py' \
  'embedded-tailscale/bin/chatgpt-drop-tsnet'; do
  /usr/bin/pkill -KILL -f "$pattern" >/dev/null 2>&1 || true
done
echo "PROCESSES_STOPPED=PASS"

for plist in \
  "$TARGET_HOME/Library/LaunchAgents/com.stefanalmare.chatgpt-drop-app.plist" \
  "$TARGET_HOME/Library/LaunchAgents/com.stefanalmare.chatgpt-drop.plist" \
  "$TARGET_HOME/Library/LaunchAgents/com.stefanalmare.chatgpt-drop-menu.plist"; do
  /bin/rm -f "$plist"
done
echo "LAUNCHAGENTS_REMOVED=PASS"

if [[ -d "$DEST" ]]; then
  /usr/bin/chflags -R nouchg,noschg "$DEST" >/dev/null 2>&1 || true
  /bin/rm -rf "$DEST"
fi
for backup in /Applications/ChatGPT\ Drop.app.pre-*; do
  /usr/bin/chflags -R nouchg,noschg "$backup" >/dev/null 2>&1 || true
  /bin/rm -rf "$backup"
done
echo "APPLICATION_REMOVED=PASS"

if [[ -d "$QA" ]]; then /bin/rm -rf "$QA"; fi
for backup in "$TARGET_HOME"/Library/Services/Send\ to\ ChatGPT\ Drop.workflow.pre-*; do /bin/rm -rf "$backup"; done
echo "FINDER_QUICK_ACTION_REMOVED=PASS"

if [[ -d "$RUNTIME" ]]; then /bin/rm -rf "$RUNTIME"; fi
for backup in "$SUPPORT"/runtime.pre-* "$SUPPORT"/runtime.new-*; do /bin/rm -rf "$backup"; done
echo "RUNTIME_REMOVED=PASS"

if [[ -d "$SUPPORT/embedded-tailscale" ]]; then /bin/rm -rf "$SUPPORT/embedded-tailscale"; fi
echo "EMBEDDED_TSNET_BINARY_REMOVED=PASS"

echo "USER_STATE_PRESERVED=$SUPPORT"
echo "LOGS_PRESERVED=$TARGET_HOME/Library/Logs/chatgpt-drop"
echo "KEYCHAIN_CREDENTIAL_PRESERVED=YES"
echo "CHATGPT_DROP_UNINSTALL=PASS"

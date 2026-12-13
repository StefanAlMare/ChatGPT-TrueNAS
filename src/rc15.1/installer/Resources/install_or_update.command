#!/bin/zsh
set -euo pipefail

SELF_DIR="$(cd "$(dirname "$0")" && pwd)"
SRC_APP="$SELF_DIR/ChatGPT Drop.app"
RUNTIME_SOURCE="$SELF_DIR/runtime/chatgpt_drop.py"
REQ_SOURCE="$SELF_DIR/runtime/requirements.txt"
WHEELHOUSE_SOURCE="$SELF_DIR/runtime/wheelhouse"
QA_HELPER_SOURCE="$SELF_DIR/runtime/send-to-chatgpt-drop.sh"
TSNET_SOURCE="$SELF_DIR/runtime/chatgpt-drop-tsnet"
TSNET_NOTICE_SOURCE="$SELF_DIR/runtime/THIRD_PARTY_NOTICES-Tailscale.md"
PY_MM_REQUIRED="$(<"$SELF_DIR/runtime/python-mm.txt")"

DEST="/Applications/ChatGPT Drop.app"
TARGET_USER="${CHATGPT_DROP_TARGET_USER:-$(/usr/bin/stat -f '%Su' /dev/console)}"
TARGET_HOME="${CHATGPT_DROP_TARGET_HOME:-/Users/$TARGET_USER}"
TARGET_UID="${CHATGPT_DROP_TARGET_UID:-$(/usr/bin/id -u "$TARGET_USER")}"
TARGET_GID="$(/usr/bin/id -g "$TARGET_USER")"
DOMAIN="gui/$TARGET_UID"
SUPPORT="$TARGET_HOME/Library/Application Support/chatgpt-drop"
RUNTIME="$SUPPORT/runtime"
QUEUE="$SUPPORT/inbox"
CONFIG="$SUPPORT/config.json"
TSNET_DIR="$SUPPORT/embedded-tailscale"
TSNET_BIN_DIR="$TSNET_DIR/bin"
TSNET_BIN="$TSNET_BIN_DIR/chatgpt-drop-tsnet"
QA="$TARGET_HOME/Library/Services/Send to ChatGPT Drop.workflow"
STAMP="$(/bin/date +%Y%m%dT%H%M%S)-$$"
MUTATIONS_STARTED=0
CONFIG_BACKUP=""
CONFIG_EXISTED=0
LEGACY_PLISTS=()
APP_PLIST="$TARGET_HOME/Library/LaunchAgents/com.stefanalmare.chatgpt-drop-app.plist"
APP_PLIST_EXISTED=0
APP_PLIST_BACKUP=""

APP_BACKUP=""
RUNTIME_BACKUP=""
QA_BACKUP=""
TSNET_BACKUP=""
APP_INSTALLED=0
RUNTIME_INSTALLED=0
QA_INSTALLED=0
TSNET_INSTALLED=0

fail() { echo "INSTALL_UPDATE_FAIL=$*" >&2; exit 1; }

as_user() {
  /bin/launchctl asuser "$TARGET_UID" /usr/bin/sudo -u "$TARGET_USER" \
    /usr/bin/env HOME="$TARGET_HOME" USER="$TARGET_USER" LOGNAME="$TARGET_USER" \
    PATH="/opt/local/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
    LANG="en_US.UTF-8" LC_ALL="en_US.UTF-8" LC_CTYPE="UTF-8" "$@"
}

python_probe() { as_user "$@"; }
choose_python() {
  as_user /usr/bin/osascript - "$@" <<'APPLESCRIPT'
on run candidates
  set selected to choose from list candidates with title "ChatGPT Drop — Python" with prompt "Choose the Python 3.14 installation to use. Keep it installed while using ChatGPT Drop." without multiple selections allowed
  if selected is false then error "Python selection cancelled" number -128
  return item 1 of selected
end run
APPLESCRIPT
}
source "$SELF_DIR/python-discovery.zsh"

stop_runtime() {
  local label pattern
  for label in \
    com.stefanalmare.chatgpt-drop-app \
    com.stefanalmare.chatgpt-drop \
    com.stefanalmare.chatgpt-drop-menu; do
    /bin/launchctl bootout "$DOMAIN/$label" >/dev/null 2>&1 || true
  done

  for pattern in \
    'ChatGPT Drop.app/Contents/MacOS/ChatGPTDrop' \
    'ChatGPT Drop.app/Contents/Resources/chatgpt-drop-core' \
    'Library/Application Support/chatgpt-drop/runtime/venv/bin/python' \
    'Library/Application Support/chatgpt-drop/runtime/chatgpt_drop.py' \
    'Library/Application Support/chatgpt-drop/runtime/core_launcher.py' \
    'Library/Application Support/ChatGPT Drop/venv/bin/python' \
    'Library/Application Support/ChatGPT Drop/chatgpt_drop.py' \
    '/ChatGPT Drop/ChatGPTDropMenu' \
    'embedded-tailscale/bin/chatgpt-drop-tsnet'; do
    /usr/bin/pkill -TERM -f "$pattern" >/dev/null 2>&1 || true
  done
  sleep 0.5
  for pattern in \
    'ChatGPT Drop.app/Contents/MacOS/ChatGPTDrop' \
    'Library/Application Support/chatgpt-drop/runtime/venv/bin/python' \
    'Library/Application Support/chatgpt-drop/runtime/chatgpt_drop.py' \
    'Library/Application Support/chatgpt-drop/runtime/core_launcher.py' \
    'Library/Application Support/ChatGPT Drop/venv/bin/python' \
    'Library/Application Support/ChatGPT Drop/chatgpt_drop.py'; do
    /usr/bin/pkill -KILL -f "$pattern" >/dev/null 2>&1 || true
  done
}

rollback() {
  local rc=$?
  [[ "${ROLLBACK_DONE:-0}" -eq 0 ]] || return "$rc"
  typeset -g ROLLBACK_DONE=1
  trap - ZERR EXIT
  set +e
  if [[ "$rc" -ne 0 && "$MUTATIONS_STARTED" -eq 1 ]]; then
    echo "ROLLBACK=BEGIN"
    stop_runtime || true

    if [[ "$APP_INSTALLED" -eq 1 && -d "$DEST" ]]; then
      /usr/bin/chflags -R nouchg,noschg "$DEST" >/dev/null 2>&1 || true
      /bin/mv "$DEST" "$DEST.failed-$STAMP" || true
    fi
    if [[ -n "$APP_BACKUP" && -d "$APP_BACKUP" && ! -e "$DEST" ]]; then
      /bin/mv "$APP_BACKUP" "$DEST" || true
      echo "ROLLBACK_APP=RESTORED"
    fi

    if [[ "$RUNTIME_INSTALLED" -eq 1 && -d "$RUNTIME" ]]; then
      /bin/mv "$RUNTIME" "$SUPPORT/runtime.failed-$STAMP" || true
    fi
    if [[ -n "$RUNTIME_BACKUP" && -d "$RUNTIME_BACKUP" && ! -e "$RUNTIME" ]]; then
      /bin/mv "$RUNTIME_BACKUP" "$RUNTIME" || true
      echo "ROLLBACK_RUNTIME=RESTORED"
    fi

    if [[ "$TSNET_INSTALLED" -eq 1 && -d "$TSNET_DIR" ]]; then
      /bin/mv "$TSNET_DIR" "$TSNET_DIR.failed-$STAMP" || true
    fi
    if [[ -n "$TSNET_BACKUP" && -d "$TSNET_BACKUP" && ! -e "$TSNET_DIR" ]]; then
      /bin/mv "$TSNET_BACKUP" "$TSNET_DIR" || true
      echo "ROLLBACK_EMBEDDED_TSNET=RESTORED"
    fi

    if [[ "$QA_INSTALLED" -eq 1 && -d "$QA" ]]; then
      /bin/mv "$QA" "$QA.failed-$STAMP" || true
    fi
    if [[ -n "$QA_BACKUP" && -d "$QA_BACKUP" && ! -e "$QA" ]]; then
      /bin/mv "$QA_BACKUP" "$QA" || true
      echo "ROLLBACK_QUICK_ACTION=RESTORED"
    fi

    if [[ -n "$CONFIG_BACKUP" && -f "$CONFIG_BACKUP" ]]; then
      /bin/cp -p "$CONFIG_BACKUP" "$CONFIG" || true
    elif [[ "$CONFIG_EXISTED" -eq 0 && -f "$CONFIG" ]]; then
      /bin/mv "$CONFIG" "$CONFIG.failed-$STAMP" || true
    fi
    if [[ "$APP_PLIST_EXISTED" -eq 1 && -f "$APP_PLIST_BACKUP" ]]; then
      /bin/cp -p "$APP_PLIST_BACKUP" "$APP_PLIST" || true
      echo "ROLLBACK_APP_LAUNCH_AGENT=RESTORED"
    elif [[ "$APP_PLIST_EXISTED" -eq 0 && -f "$APP_PLIST" ]]; then
      /bin/mv "$APP_PLIST" "$APP_PLIST.failed-$STAMP" || true
    fi
    for original in "${LEGACY_PLISTS[@]}"; do
      [[ ! -e "$original" && -f "$original.pre-$STAMP" ]] && /bin/mv "$original.pre-$STAMP" "$original" || true
    done
    if [[ -d "$DEST" ]]; then
      as_user /usr/bin/open -g "$DEST" >/dev/null 2>&1 || true
      echo "ROLLBACK_RELAUNCH=ATTEMPTED"
    fi
  fi
  exit "$rc"
}
trap rollback ZERR EXIT

echo "=== ChatGPT Drop RC15.1 Update-Keychain Preview — INSTALL / UPDATE ==="
[[ "$(uname -s)" == "Darwin" ]] || fail "MACOS_REQUIRED"
[[ "$EUID" -eq 0 ]] || fail "ADMIN_AUTHORIZATION_REQUIRED"
[[ -n "$TARGET_USER" && "$TARGET_USER" != "root" ]] || fail "TARGET_USER_INVALID"
[[ -d "$TARGET_HOME" ]] || fail "TARGET_HOME_INVALID:$TARGET_HOME"
[[ -d "$SRC_APP" ]] || fail "SOURCE_APP_NOT_FOUND"
[[ -f "$RUNTIME_SOURCE" && -f "$REQ_SOURCE" && -d "$WHEELHOUSE_SOURCE" ]] || fail "RUNTIME_PAYLOAD_MISSING"
[[ -f "$QA_HELPER_SOURCE" ]] || fail "QUICK_ACTION_HELPER_MISSING"
[[ -x "$TSNET_SOURCE" && -f "$TSNET_NOTICE_SOURCE" ]] || fail "EMBEDDED_TSNET_PAYLOAD_MISSING"
/usr/bin/codesign --verify --strict --verbose=2 "$TSNET_SOURCE" || fail "EMBEDDED_TSNET_SOURCE_SIGNATURE_INVALID"
echo "EMBEDDED_TSNET_SOURCE_SIGNATURE=PASS"

echo "ADMIN_AUTHORIZATION=PASS"
echo "TARGET_USER=$TARGET_USER"
echo "TARGET_UID=$TARGET_UID"

/usr/bin/codesign --verify --deep --strict --verbose=2 "$SRC_APP" || fail "SOURCE_APP_SIGNATURE_INVALID"
SOURCE_SIG="$(/usr/bin/codesign -dv --verbose=4 "$SRC_APP" 2>&1 || true)"
echo "$SOURCE_SIG" | /usr/bin/grep -Fq 'Authority=Developer ID Application:' || fail "SOURCE_DEVELOPER_ID_MISSING"
echo "$SOURCE_SIG" | /usr/bin/grep -Fq 'TeamIdentifier=YWVVK7QZ6X' || fail "SOURCE_TEAM_ID_MISMATCH"
echo "SOURCE_APP_SIGNATURE=PASS"

PYTHON="$(find_python || true)"
[[ -n "$PYTHON" ]] || fail "Install standard Intel CPython 3.14 from python.org, MacPorts or Homebrew. No compatible Python was selected. Existing installation preserved."
echo "RUNTIME_PYTHON=$PYTHON"
echo "RUNTIME_PYTHON_MM=$PY_MM_REQUIRED"

# Reject symlinked destinations before any privileged mutations.
for guarded in "$TARGET_HOME/Library" "$TARGET_HOME/Library/Application Support" "$SUPPORT" "$RUNTIME" "$CONFIG" "$QUEUE" "$TSNET_DIR" "$DEST" "$QA" "$APP_PLIST"; do
  [[ ! -L "$guarded" ]] || fail "SYMLINK_DESTINATION:$guarded"
done
/bin/mkdir -p "$SUPPORT" "$QUEUE"
/usr/sbin/chown "$TARGET_UID:$TARGET_GID" "$SUPPORT" "$QUEUE"
# Offline preflight runs before stopping or changing the installed app.
PREFLIGHT="$(as_user /usr/bin/mktemp -d "$SUPPORT/python-preflight.XXXXXXXX")"
as_user /bin/zsh "$SELF_DIR/build-runtime.zsh" "$PYTHON" "$SELF_DIR/runtime" "$PREFLIGHT/runtime" || fail "PYTHON_OFFLINE_PREFLIGHT_FAILED; existing installation preserved"
echo "PREFLIGHT_RUNTIME=$PREFLIGHT/runtime"
# Validate the configured credential before stopping an existing installation.
if [[ -f "$CONFIG" ]]; then
  CHECK_LOG="$PREFLIGHT/credential-check.log"
  if as_user "$PREFLIGHT/runtime/venv/bin/python" "$PREFLIGHT/runtime/startup_health.py" --credential-check "$CONFIG" > "$CHECK_LOG" 2>&1; then
    echo "CREDENTIAL_AVAILABLE=PASS"
  else
    /bin/cat "$CHECK_LOG"
    CREDENTIAL_RESULT="$(/usr/bin/sed -n 's/^STARTUP_RESULT=//p' "$CHECK_LOG" | /usr/bin/tail -1)"
    fail "${CREDENTIAL_RESULT:-CORE_START_FAILED}"
  fi
fi
CONFIG_EXISTED=0
if [[ -f "$CONFIG" ]]; then
  CONFIG_EXISTED=1
  CONFIG_BACKUP="$CONFIG.pre-$STAMP"
  /bin/cp -p "$CONFIG" "$CONFIG_BACKUP"
fi
if [[ -f "$APP_PLIST" ]]; then
  APP_PLIST_EXISTED=1
  APP_PLIST_BACKUP="$APP_PLIST.pre-$STAMP"
  /bin/cp -p "$APP_PLIST" "$APP_PLIST_BACKUP"
fi
MUTATIONS_STARTED=1
stop_runtime
echo "OLD_PROCESSES_STOPPED=PASS"

for plist in \
  "$TARGET_HOME/Library/LaunchAgents/com.stefanalmare.chatgpt-drop.plist" \
  "$TARGET_HOME/Library/LaunchAgents/com.stefanalmare.chatgpt-drop-menu.plist"; do
  if [[ -f "$plist" ]]; then
    /bin/mv "$plist" "$plist.pre-$STAMP"
    LEGACY_PLISTS+=("$plist")
  fi
done

/bin/mkdir -p "$SUPPORT" "$QUEUE"
/usr/sbin/chown -R "$TARGET_UID:$TARGET_GID" "$SUPPORT"

if [[ -d "$TSNET_DIR" ]]; then
  TSNET_BACKUP="$SUPPORT/embedded-tailscale.pre-$STAMP"
  /bin/mv "$TSNET_DIR" "$TSNET_BACKUP"
fi
TSNET_INSTALLED=1
/bin/mkdir -p "$TSNET_BIN_DIR"
/usr/bin/install -m 0755 "$TSNET_SOURCE" "$TSNET_BIN"
/usr/bin/install -m 0644 "$TSNET_NOTICE_SOURCE" "$TSNET_DIR/THIRD_PARTY_NOTICES.md"
/usr/sbin/chown -R "$TARGET_UID:$TARGET_GID" "$TSNET_DIR"
TSNET_INSTALLED=1
/usr/bin/codesign --verify --strict --verbose=2 "$TSNET_BIN" || fail "EMBEDDED_TSNET_INSTALLED_SIGNATURE_INVALID"
echo "EMBEDDED_TSNET_INSTALL=PASS"

if [[ -d "$RUNTIME" ]]; then
  RUNTIME_BACKUP="$SUPPORT/runtime.pre-$STAMP"
  /bin/mv "$RUNTIME" "$RUNTIME_BACKUP"
fi
RUNTIME_INSTALLED=1
as_user /bin/zsh "$SELF_DIR/build-runtime.zsh" "$PYTHON" "$SELF_DIR/runtime" "$RUNTIME"
echo "RUNTIME_INSTALL=PASS"

as_user "$RUNTIME/venv/bin/python" - "$CONFIG" "$QUEUE" <<'PY'
from pathlib import Path
import json, os, sys
config = Path(sys.argv[1])
queue = Path(sys.argv[2])
queue.mkdir(parents=True, exist_ok=True)
data = {}
if config.exists():
    try:
        parsed = json.loads(config.read_text(encoding="utf-8"))
        if not isinstance(parsed, dict):
            raise ValueError("Expected a configuration object")
        data = parsed
    except Exception as exc:
        raise RuntimeError("Existing configuration is invalid; refusing to overwrite") from exc
defaults = {
    "server": "192.0.2.123",
    "share": "ChatGPTDrop",
    "username": "user",
    "remote_root": "ChatGPT-Live",
    "drop_dir": str(queue),
    "quiet_seconds": float(data.get("quiet_seconds", 2.5) or 2.5),
    "stable_seconds": float(data.get("stable_seconds", 2.0) or 2.0),
    "verify_remote_sha256": True,
}
for key, value in defaults.items():
    data.setdefault(key, value)
data["drop_dir"] = str(queue)
config.parent.mkdir(parents=True, exist_ok=True)
tmp = config.with_name(config.name + ".tmp")
tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
os.replace(tmp, config)
print("CONFIG_REPAIR=PASS")
PY
echo "REMOTE_ROOT=ChatGPT-Live"
echo "LOCAL_QUEUE=$QUEUE"

if [[ -d "$DEST" ]]; then
  /usr/bin/chflags -R nouchg,noschg "$DEST" >/dev/null 2>&1 || true
  APP_BACKUP="$DEST.pre-$STAMP"
  /bin/mv "$DEST" "$APP_BACKUP"
fi
APP_INSTALLED=1
/bin/cp -R "$SRC_APP" "$DEST"
/usr/sbin/chown -R root:wheel "$DEST"
/usr/bin/codesign --verify --deep --strict --verbose=2 "$DEST" || fail "INSTALLED_APP_SIGNATURE_INVALID"
INSTALLED_SIG="$(/usr/bin/codesign -dv --verbose=4 "$DEST" 2>&1 || true)"
echo "$INSTALLED_SIG" | /usr/bin/grep -Fq 'Authority=Developer ID Application:' || fail "INSTALLED_DEVELOPER_ID_MISSING"
echo "$INSTALLED_SIG" | /usr/bin/grep -Fq 'TeamIdentifier=YWVVK7QZ6X' || fail "INSTALLED_TEAM_ID_MISMATCH"
echo "INSTALLED_APP_SIGNATURE=PASS"

if [[ -d "$QA" ]]; then
  QA_BACKUP="$TARGET_HOME/Library/Services/Send to ChatGPT Drop.workflow.pre-$STAMP"
  /bin/mv "$QA" "$QA_BACKUP"
fi
QA_INSTALLED=1
/bin/mkdir -p "$QA/Contents"
cat > "$QA/Contents/Info.plist" <<'QINFO'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>NSServices</key><array><dict>
<key>NSBackgroundColorName</key><string>background</string>
<key>NSIconName</key><string>NSActionTemplate</string>
<key>NSMenuItem</key><dict><key>default</key><string>Send to ChatGPT Drop</string></dict>
<key>NSMessage</key><string>runWorkflowAsService</string>
<key>NSRequiredContext</key><dict><key>NSApplicationIdentifier</key><string>com.apple.finder</string></dict>
<key>NSSendFileTypes</key><array><string>public.item</string></array>
</dict></array>
</dict></plist>
QINFO

cat > "$QA/Contents/document.wflow" <<'QWF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>AMApplicationBuild</key><string>523</string>
<key>AMApplicationVersion</key><string>2.10</string>
<key>AMDocumentVersion</key><string>2</string>
<key>actions</key><array><dict><key>action</key><dict>
<key>AMAccepts</key><dict><key>Container</key><string>List</string><key>Optional</key><true/><key>Types</key><array><string>com.apple.cocoa.path</string></array></dict>
<key>AMActionVersion</key><string>2.0.3</string>
<key>AMApplication</key><array><string>Automator</string></array>
<key>AMCategory</key><string>AMCategoryUtilities</string>
<key>AMIconName</key><string>Automator</string>
<key>AMKeywords</key><array><string>Shell</string><string>Script</string></array>
<key>AMName</key><string>Run Shell Script</string>
<key>AMProvides</key><dict><key>Container</key><string>List</string><key>Types</key><array><string>com.apple.cocoa.string</string></array></dict>
<key>ActionBundlePath</key><string>/System/Library/Automator/Run Shell Script.action</string>
<key>ActionName</key><string>Run Shell Script</string>
<key>ActionParameters</key><dict>
<key>COMMAND_STRING</key><string>HELPER="$HOME/Library/Application Support/chatgpt-drop/runtime/send-to-chatgpt-drop.sh"
if [[ ! -x "$HELPER" ]]; then
  exit 72
fi
"$HELPER" "$@"</string>
<key>CheckedForUserDefaultShell</key><true/>
<key>inputMethod</key><integer>1</integer>
<key>shell</key><string>/bin/zsh</string>
<key>source</key><string></string>
</dict>
<key>BundleIdentifier</key><string>com.apple.RunShellScript</string>
<key>CFBundleVersion</key><string>2.0.3</string>
<key>CanShowSelectedItemsWhenRun</key><false/>
<key>CanShowWhenRun</key><true/>
<key>Category</key><array><string>AMCategoryUtilities</string></array>
<key>Class Name</key><string>RunShellScriptAction</string>
<key>InputUUID</key><string>71100001-7110-4711-8110-000000000001</string>
<key>Keywords</key><array><string>Shell</string><string>Script</string></array>
<key>OutputUUID</key><string>71100001-7110-4711-8110-000000000002</string>
<key>UUID</key><string>71100001-7110-4711-8110-000000000003</string>
<key>UnlocalizedApplications</key><array><string>Automator</string></array>
</dict></dict></array>
<key>connectors</key><dict/>
<key>workflowMetaData</key><dict>
<key>applicationBundleID</key><string>com.apple.finder</string>
<key>applicationPath</key><string>/System/Library/CoreServices/Finder.app</string>
<key>inputTypeIdentifier</key><string>com.apple.Automator.fileSystemObject</string>
<key>outputTypeIdentifier</key><string>com.apple.Automator.nothing</string>
<key>presentationMode</key><integer>15</integer>
<key>processesInput</key><integer>0</integer>
<key>serviceApplicationBundleID</key><string>com.apple.finder</string>
<key>serviceApplicationPath</key><string>/System/Library/CoreServices/Finder.app</string>
<key>serviceInputTypeIdentifier</key><string>com.apple.Automator.fileSystemObject</string>
<key>serviceOutputTypeIdentifier</key><string>com.apple.Automator.nothing</string>
<key>serviceProcessesInput</key><integer>0</integer>
<key>systemImageName</key><string>NSActionTemplate</string>
<key>useAutomaticInputType</key><integer>0</integer>
<key>workflowTypeIdentifier</key><string>com.apple.Automator.servicesMenu</string>
</dict>
</dict></plist>
QWF
/usr/bin/plutil -lint "$QA/Contents/Info.plist" >/dev/null || fail "QUICK_ACTION_INFO_INVALID"
/usr/bin/plutil -lint "$QA/Contents/document.wflow" >/dev/null || fail "QUICK_ACTION_WORKFLOW_INVALID"
/usr/sbin/chown -R "$TARGET_UID:$TARGET_GID" "$QA"
QA_INSTALLED=1

if [[ -x /System/Library/CoreServices/pbs ]]; then
  as_user /System/Library/CoreServices/pbs -flush >/dev/null 2>&1 || true
fi
echo "FINDER_QUICK_ACTION_INSTALLED=PASS"
echo "FINDER_QUICK_ACTION_PATH=$QA"

echo "LEGACY_DESKTOP_DROP=PRESERVED"

STARTUP_TOKEN="$(/usr/bin/uuidgen)"
STARTUP_DIR="$SUPPORT/startup/$STARTUP_TOKEN"
as_user /bin/mkdir -p "$STARTUP_DIR"
as_user /bin/chmod 0700 "$STARTUP_DIR"
echo "STARTUP_SESSION=$STARTUP_TOKEN"
echo "STARTUP_EVIDENCE=$STARTUP_DIR"
if ! as_user /usr/bin/open -g "$DEST" --args --startup-token "$STARTUP_TOKEN"; then
  fail "APP_START_FAILED"
fi
STARTUP_LOG="$STARTUP_DIR/verification.log"
INSTALL_VERIFIED=0
if as_user "$RUNTIME/venv/bin/python" "$RUNTIME/startup_health.py" "$STARTUP_DIR" "$DEST/Contents/MacOS/ChatGPTDrop" "$RUNTIME/core_launcher.py" 90 > "$STARTUP_LOG" 2>&1; then
  INSTALL_VERIFIED=1
  /bin/cat "$STARTUP_LOG"
  echo "CORE_VERIFIED=PASS"
else
  /bin/cat "$STARTUP_LOG"
  STARTUP_RESULT="$(/usr/bin/sed -n 's/^STARTUP_RESULT=//p' "$STARTUP_LOG" | /usr/bin/tail -1)"
  if [[ "$CONFIG_EXISTED" -eq 0 && "$STARTUP_RESULT" == CREDENTIAL_NOT_FOUND ]]; then
    echo "INSTALL_UPDATE_STATE=CREDENTIAL_NOT_FOUND"
    echo "CONFIGURATION_REQUIRED=YES"
  else
    fail "${STARTUP_RESULT:-CORE_START_FAILED}"
  fi
fi

echo "BACKUPS_RETAINED=YES"
echo "RUNTIME_BACKUP=$RUNTIME_BACKUP"
echo "CONFIG_BACKUP=$CONFIG_BACKUP"

trap - ZERR EXIT
if [[ "$INSTALL_VERIFIED" -eq 1 ]]; then
  echo "CHATGPT_DROP_INSTALL_UPDATE=PASS"
else
  echo "CHATGPT_DROP_INSTALL_UPDATE=WAITING_FOR_CONFIGURATION"
fi
echo "RUNTIME_MODEL=venv-python-source"
echo "PYINSTALLER=DISABLED"
echo "USER_DATA_PRESERVED=YES"
echo "KEYCHAIN_CREDENTIAL_PRESERVED=YES"

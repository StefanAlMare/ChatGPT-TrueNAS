#!/bin/zsh
set -u
QUEUE="$HOME/Library/Application Support/chatgpt-drop/inbox"
LOGDIR="$HOME/Library/Logs/chatgpt-drop"
LOG="$LOGDIR/quick-action.log"
/bin/mkdir -p "$QUEUE" "$LOGDIR"
count=0

stage_one() {
  local src="$1"
  [[ -f "$src" ]] || {
    echo "$(/bin/date -u '+%Y-%m-%dT%H:%M:%SZ') SKIP_NOT_FILE=$src" >> "$LOG"
    return 0
  }
  local name="${src:t}"
  local stem="${name:r}"
  local ext="${name:e}"
  local dst="$QUEUE/$name"
  local n=1
  while [[ -e "$dst" ]]; do
    if [[ -n "$ext" ]]; then
      dst="$QUEUE/$stem ($n).$ext"
    else
      dst="$QUEUE/$name ($n)"
    fi
    n=$((n+1))
  done
  local tmp="$QUEUE/.incoming-$RANDOM-$$-$n"
  if /bin/cp -p "$src" "$tmp" && /bin/mv "$tmp" "$dst"; then
    count=$((count+1))
    echo "$(/bin/date -u '+%Y-%m-%dT%H:%M:%SZ') QUEUED=$dst" >> "$LOG"
  else
    /bin/rm -f "$tmp" >/dev/null 2>&1 || true
    echo "$(/bin/date -u '+%Y-%m-%dT%H:%M:%SZ') COPY_FAIL=$src" >> "$LOG"
  fi
}

if [[ "$#" -gt 0 ]]; then
  for src in "$@"; do stage_one "$src"; done
else
  while IFS= read -r src; do
    [[ -n "$src" ]] && stage_one "$src"
  done
fi

if [[ "$count" -gt 0 ]]; then
  echo "$(/bin/date -u '+%Y-%m-%dT%H:%M:%SZ') QUICK_ACTION_ACCEPTED=$count" >> "$LOG"
  /usr/bin/open -g -a "ChatGPT Drop" >/dev/null 2>&1 || true
  if [[ -f /System/Library/Sounds/Pop.aiff ]]; then
    /usr/bin/afplay /System/Library/Sounds/Pop.aiff >/dev/null 2>&1 &
  fi
  exit 0
fi

echo "$(/bin/date -u '+%Y-%m-%dT%H:%M:%SZ') QUICK_ACTION_NO_INPUT" >> "$LOG"
exit 2

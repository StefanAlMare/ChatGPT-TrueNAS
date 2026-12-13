# Sourced by the installer. python_probe runs with the target user's privileges.
python_candidates() {
  print -rl -- \
    /opt/local/bin/python3.14 /opt/local/bin/python3 \
    /Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14 \
    /usr/local/bin/python3.14 /usr/local/bin/python3 \
    /usr/local/opt/python@3.14/bin/python3.14 \
    /opt/homebrew/bin/python3.14 /opt/homebrew/bin/python3 \
    /opt/homebrew/opt/python@3.14/bin/python3.14
}

compatible_python() {
  [[ "$1" == /* && -x "$1" ]] || return 1
  python_probe "$1" -I -c '
import sys, platform, sysconfig, venv, ensurepip, ssl, os
assert sys.implementation.name == "cpython"
assert sys.version_info[:2] == (3, 14)
assert platform.system() == "Darwin" and platform.machine() == "x86_64"
assert not sysconfig.get_config_var("Py_GIL_DISABLED")
assert not sysconfig.get_config_var("Py_DEBUG")
print(os.path.realpath(sys.executable))
' 2>/dev/null
}

find_python() {
  local candidate real selected
  local -a valid reals
  if [[ -n "${CHATGPT_DROP_PYTHON:-}" ]]; then
    compatible_python "$CHATGPT_DROP_PYTHON" >/dev/null || return 1
    print -r -- "$CHATGPT_DROP_PYTHON"
    return 0
  fi
  while IFS= read -r candidate; do
    real="$(compatible_python "$candidate")" || continue
    (( ${reals[(Ie)$real]} )) && continue
    valid+=("$candidate")
    reals+=("$real")
  done < <(python_candidates)
  (( ${#valid} )) || return 1
  if (( ${#valid} == 1 )); then
    print -r -- "$valid[1]"
    return 0
  fi
  selected="$(choose_python "${valid[@]}")" || return 1
  (( ${valid[(Ie)$selected]} )) || return 1
  print -r -- "$selected"
}

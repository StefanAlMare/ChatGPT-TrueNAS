#!/bin/zsh
set -euo pipefail
source "$1/python-discovery.zsh"
python_probe() { "$@"; }
choose_python() { print -r -- "$1"; }
CHATGPT_DROP_PYTHON=/opt/local/bin/python3.14
[[ "$(find_python)" == /opt/local/bin/python3.14 ]]
print 'EXPLICIT_MACPORTS_NATIVE=PASS'
CHATGPT_DROP_PYTHON=/usr/bin/false
if find_python >/dev/null; then exit 1; fi
print 'INVALID_OVERRIDE_REJECTED=PASS'
unset CHATGPT_DROP_PYTHON
# Candidate inventory is tested independently of local interpreter availability.
paths="$(python_candidates)"
[[ "$paths" == *'/Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14'* ]]
[[ "$paths" == *'/usr/local/opt/python@3.14/bin/python3.14'* ]]
[[ "$paths" == *'/opt/local/bin/python3.14'* ]]
print 'THREE_DISTRIBUTIONS_CANDIDATE_PATHS=PASS'
python_candidates() { print -rl /opt/local/bin/python3.14 /opt/local/bin/python3; }
choose_python() { return 1; }
[[ "$(find_python)" == /opt/local/bin/python3.14 ]]
print 'REAL_INTERPRETER_ALIASES_DEDUPLICATED=PASS'
python_candidates() { print -rl /usr/bin/false /nonexistent/python; }
if find_python >/dev/null; then exit 1; fi
print 'NO_COMPATIBLE_PYTHON_REJECTED=PASS'
# Deterministic selection and cancellation use simulated compatible candidates.
python_candidates() { print -rl /simulated/macports /simulated/pythonorg /simulated/homebrew; }
compatible_python() { print -r -- "$1"; }
choose_python() { print -r -- /simulated/pythonorg; }
[[ "$(find_python)" == /simulated/pythonorg ]]
choose_python() { return 1; }
if find_python >/dev/null; then exit 1; fi
print 'MULTIPLE_CANDIDATES_SELECTION_AND_CANCEL_SIMULATED=PASS'

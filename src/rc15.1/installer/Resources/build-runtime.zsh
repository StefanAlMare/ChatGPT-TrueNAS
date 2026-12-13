#!/bin/zsh
set -euo pipefail
# All paths are passed explicitly. Never move this directory after creation.
PYTHON="$1"
PAYLOAD="$2"
FINAL="$3"
[[ ! -e "$FINAL" && ! -L "$FINAL" ]] || { print -u2 'Runtime destination already exists'; exit 1; }
/bin/mkdir -p "$FINAL"
/bin/cp "$PAYLOAD/chatgpt_drop.py" "$PAYLOAD/core_launcher.py" "$PAYLOAD/startup_health.py" "$PAYLOAD/requirements.txt" "$PAYLOAD/send-to-chatgpt-drop.sh" "$FINAL/"
/bin/chmod 0755 "$FINAL/send-to-chatgpt-drop.sh"
"$PYTHON" -I -m venv "$FINAL/venv"
"$FINAL/venv/bin/python" -I -m pip --isolated install --no-cache-dir \
  --no-index --find-links "$PAYLOAD/wheelhouse" -r "$FINAL/requirements.txt"
"$FINAL/venv/bin/python" -I -m pip --isolated check
"$FINAL/venv/bin/python" -I - "$FINAL" <<'PY'
import ast, inspect, os, pathlib, subprocess, sys
import keyring, platformdirs, pyperclip, smbclient, cffi, spnego
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
Cipher(algorithms.AES(bytes(32)), modes.GCM(bytes(12))).encryptor().finalize()
root = pathlib.Path(sys.argv[1])
assert pathlib.Path(sys.prefix).resolve() == (root / 'venv').resolve()
ast.parse((root / 'chatgpt_drop.py').read_text())
# Correct the entry point shipped by the pinned pyspnego wheel.
from spnego.__main__ import main
if inspect.signature(main).parameters:
    p = root / 'venv/bin/pyspnego-parse'
    text = p.read_text()
    p.write_text(text.replace('sys.exit(main())', 'sys.exit(main(sys.argv[1:]))'))
for p in (root / 'venv/bin').iterdir():
    if p.is_symlink():
        assert p.exists(), f'Broken symlink: {p.name}'
        continue
    if not p.is_file():
        continue
    text = p.read_text(errors='replace')
    assert 'runtime.new-' not in text, p.name
    if os.access(p, os.X_OK) and p.name in ('pip', 'pip3', 'keyring', 'cffi-gen-src', 'pyspnego-parse'):
        subprocess.run([str(p), '--help'], check=True, stdout=subprocess.DEVNULL)
(root / 'python-origin.txt').write_text(sys.base_prefix + '\n')
print('FINAL_PATH_RUNTIME_SELF_TEST=PASS')
PY

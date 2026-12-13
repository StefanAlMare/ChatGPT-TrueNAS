"""Per-launch evidence only. Does not access credentials or perform transfers."""
from __future__ import annotations
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
import uuid

SERVICE = "ChatGPT Drop TrueNAS SMB"


def configured_account(config: Path) -> str:
    value = json.loads(config.read_text(encoding="utf-8"))
    account = value.get("username") if isinstance(value, dict) else None
    if not isinstance(account, str) or not account.strip():
        raise ValueError("CONFIG_ACCOUNT_INVALID")
    return account


def credential_check(config: Path) -> str:
    try:
        import keyring
        account = configured_account(config)
        password = keyring.get_password(SERVICE, account)
        exists = bool(password)
        del password
        return "CREDENTIAL_AVAILABLE" if exists else "CREDENTIAL_NOT_FOUND"
    except Exception as error:
        print("CREDENTIAL_CHECK_ERROR=" + type(error).__name__, flush=True)
        return "CORE_START_FAILED"


def read(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write(path: Path, value: dict) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = path.with_name(path.name + f".{os.getpid()}.tmp")
    with temp.open("w", encoding="utf-8") as stream:
        os.chmod(temp, 0o600)
        json.dump(value, stream, sort_keys=True)
    os.replace(temp, path)


class Health:
    def __init__(self, support: Path, token: str):
        uuid.UUID(token)
        self.token = token
        self.directory = support / "startup" / token
        self.lock = threading.Lock()
        self.state = {"token": token, "python_pid": os.getpid(), "sequence": 0}

    def publish(self, state: str, **fields) -> None:
        with self.lock:
            self.state.update(fields, state=state, updated_at=time.time())
            write(self.directory / "python.json", self.state)

    def ready(self) -> None:
        self.publish("ENGINE_INITIALIZED", initialized=True)
        threading.Thread(target=self.respond, daemon=True, name="startup-health").start()

    def respond(self) -> None:
        while True:
            challenge = read(self.directory / "challenge.json")
            with self.lock:
                if self.state.get("state") != "ENGINE_INITIALIZED":
                    return
                if challenge.get("token") == self.token:
                    self.state["nonce"] = challenge.get("nonce")
                self.state["sequence"] += 1
                self.state["updated_at"] = time.time()
                write(self.directory / "python.json", self.state)
            time.sleep(0.2)


def alive(pid: object, expected: str) -> bool:
    if not isinstance(pid, int) or pid <= 1:
        return False
    try:
        os.kill(pid, 0)
        result = subprocess.run(["/bin/ps", "-p", str(pid), "-o", "uid=", "-o", "command="],
                                capture_output=True, text=True, timeout=2)
        uid, command = result.stdout.strip().split(None, 1)
        return int(uid) == os.getuid() and expected in command
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return False


def verify(directory: Path, app_executable: str, launcher: str, timeout: float = 90) -> str:
    token = directory.name
    uuid.UUID(token)
    nonce = str(uuid.uuid4())
    write(directory / "challenge.json", {"token": token, "nonce": nonce})
    deadline = time.monotonic() + timeout
    first_ack = None
    first_sequence = None
    saw_gui = False
    saw_child = False
    last_phase = None
    while time.monotonic() < deadline:
        gui = read(directory / "gui.json")
        python = read(directory / "python.json")
        if gui.get("token") != token:
            gui = {}
        if python.get("token") != token:
            python = {}
        phase = (gui.get("state"), python.get("state"))
        if phase != last_phase:
            print("STARTUP_PHASE=" + "/".join(str(x or "WAITING") for x in phase), flush=True)
            last_phase = phase
        # Credential errors are authoritative even if the helper subsequently exits.
        for record in (python, gui):
            if record.get("state") in {"CREDENTIAL_NOT_FOUND", "CORE_START_FAILED"}:
                return record["state"]
        if gui and not alive(gui.get("gui_pid"), app_executable):
            return "APP_EXITED"
        saw_gui |= bool(gui)
        if gui.get("state") == "CORE_EXITED" or python.get("state") == "CORE_EXITED":
            return "CORE_EXITED"
        pid = gui.get("helper_pid")
        if pid is not None:
            saw_child = True
            # exec in the shell wrapper preserves the helper PID as the Python PID.
            if python.get("python_pid") == pid:
                if not alive(pid, launcher):
                    return "CORE_EXITED"
                if (python.get("state") == "ENGINE_INITIALIZED" and python.get("initialized") is True
                        and python.get("nonce") == nonce):
                    sequence = python.get("sequence", 0)
                    if first_ack is None:
                        first_ack, first_sequence = time.monotonic(), sequence
                    elif sequence > first_sequence and time.monotonic() - first_ack >= 1.0:
                        return "CORE_VERIFIED"
            elif not alive(pid, "chatgpt-drop-core"):
                # During exec, a first Python record may still be being written.
                if python:
                    return "CORE_EXITED"
        time.sleep(0.1)
    if not saw_gui:
        return "APP_START_TIMEOUT"
    return "CORE_START_TIMEOUT"


if __name__ == "__main__":
    if sys.argv[1] == "--credential-check":
        result = credential_check(Path(sys.argv[2]))
        print("STARTUP_RESULT=" + result, flush=True)
        raise SystemExit(0 if result == "CREDENTIAL_AVAILABLE" else 1)
    result = verify(Path(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else 90)
    print("STARTUP_RESULT=" + result, flush=True)
    raise SystemExit(0 if result == "CORE_VERIFIED" else 1)

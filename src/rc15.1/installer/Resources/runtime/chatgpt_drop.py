from __future__ import annotations

import argparse
import atexit
import getpass
import hashlib
import json
import logging
import ntpath
import os
import platform
import plistlib
import selectors
import threading
import shutil
import socket
import subprocess
import sys
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import keyring
import pyperclip
import smbclient
from platformdirs import user_config_dir, user_log_dir

APP = "ChatGPT Drop"
SLUG = "chatgpt-drop"
SERVICE = "ChatGPT Drop TrueNAS SMB"
SERVER = "192.0.2.123"
TAILSCALE_PEER = ""
SMB_PROBE_TIMEOUT = 1.25
TAILSCALE_TARGET = ""
TAILSCALE_AUTH_SERVICE = "ChatGPT Drop Tailscale Auth"
TAILSCALE_AUTH_ACCOUNT = "auth-key"
TAILSCALE_DIAL_ATTEMPTS = 6
TAILSCALE_DIAL_TIMEOUT = 15.0
TAILSCALE_DIAL_RETRY_DELAY = 2.0
TAILSCALE_PROXY_START_TIMEOUT = 110.0
SHARE = "ChatGPTDrop"
USER = "user"
REMOTE_ROOT = "ChatGPT-Live"
QUIET = 2.5
STABLE = 2.0
POLL = 0.5
CHUNK = 4 * 1024 * 1024
STATUS_PROTOCOL_VERSION = 1
STORAGE_BACKEND_ABSTRACTION_VERSION = 1

EXT = {
    "Poze": {
        ".jpg", ".jpeg", ".png", ".heic", ".heif", ".tif", ".tiff", ".gif",
        ".webp", ".bmp", ".dng", ".raw", ".cr2", ".cr3", ".nef", ".arw",
    },
    "Documente": {
        ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".xlsm", ".csv", ".tsv",
        ".ods", ".odt", ".rtf", ".ppt", ".pptx", ".pages", ".numbers", ".key",
    },
    "Loguri": {
        ".log", ".ioreg", ".ips", ".trace", ".spindump", ".diag", ".plist",
        ".yaml", ".yml", ".toml", ".xml",
    },
    "Arhive": {
        ".zip", ".rar", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".txz",
        ".dmg", ".iso",
    },
    "Video": {".mov", ".mp4", ".m4v", ".mkv", ".avi", ".webm", ".mts", ".m2ts"},
    "Audio": {".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg", ".opus", ".aiff", ".aif"},
}
CATS = tuple(EXT) + ("Diverse",)


def config_root() -> Path:
    return Path(user_config_dir(SLUG, "StefanAlMare"))


def cfg_path() -> Path:
    return config_root() / "config.json"


def journal_path() -> Path:
    return config_root() / "active-batch.json"


def log_path() -> Path:
    return Path(user_log_dir(SLUG, "StefanAlMare")) / "chatgpt-drop.log"


def desktop() -> Path:
    system = platform.system()
    if system == "Windows":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [
                    ("Data1", wintypes.DWORD),
                    ("Data2", wintypes.WORD),
                    ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8),
                ]

            def guid(text: str) -> GUID:
                import uuid as _uuid
                u = _uuid.UUID(text)
                d4 = (ctypes.c_ubyte * 8).from_buffer_copy(u.bytes[8:])
                return GUID(u.time_low, u.time_mid, u.time_hi_version, d4)

            folder_id = guid("B4BFCC3A-DB2C-424C-B029-7FE99A87C641")
            out = ctypes.c_wchar_p()
            hr = ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(folder_id), 0, None, ctypes.byref(out)
            )
            if hr == 0 and out.value:
                path = Path(out.value)
                ctypes.windll.ole32.CoTaskMemFree(out)
                return path
        except Exception:
            pass
    elif system == "Linux":
        try:
            proc = subprocess.run(
                ["xdg-user-dir", "DESKTOP"],
                check=False,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=3,
            )
            value = proc.stdout.strip()
            if value:
                return Path(value)
        except Exception:
            pass
        xdg = Path.home() / ".config" / "user-dirs.dirs"
        if xdg.exists():
            for line in xdg.read_text(encoding="utf-8", errors="replace").splitlines():
                if line.startswith("XDG_DESKTOP_DIR="):
                    value = line.split("=", 1)[1].strip().strip('"')
                    value = value.replace("$HOME", str(Path.home()))
                    return Path(value)
    return Path.home() / "Desktop"


@dataclass
class Config:
    server: str = SERVER
    smb_port: int = 445
    share: str = SHARE
    username: str = USER
    remote_root: str = REMOTE_ROOT
    tailscale_target: str = ""
    drop_dir: str = ""
    quiet_seconds: float = QUIET
    stable_seconds: float = STABLE
    verify_remote_sha256: bool = True

    def __post_init__(self) -> None:
        if not self.drop_dir:
            self.drop_dir = str(desktop() / APP)

    @classmethod
    def load(cls) -> "Config":
        p = cfg_path()
        if not p.exists():
            return cls()
        base = asdict(cls())
        base.update(json.loads(p.read_text(encoding="utf-8")))
        return cls(**base)

    def save(self) -> None:
        p = cfg_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )


@dataclass
class Item:
    name: str
    category: str
    relative_path: str
    bytes: int
    sha256: str


def setup_logging() -> None:
    p = log_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(p, encoding="utf-8"), logging.StreamHandler(sys.stdout)],
    )


def classify(p: Path) -> str:
    suffix = p.suffix.lower()
    for cat, exts in EXT.items():
        if suffix in exts:
            return cat
    return "Diverse"


def sha_local(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def sha_remote(path: str, port: int) -> str:
    h = hashlib.sha256()
    with smbclient.open_file(path, "rb", port=port) as f:
        while True:
            block = f.read(CHUNK)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def unc(c: Config, *parts: str) -> str:
    return ntpath.join(rf"\\{c.server}\{c.share}", *parts)


_TSNET_PROCESS: subprocess.Popen[str] | None = None
_TSNET_PORT: int | None = None


def remote_access_status_path() -> Path:
    return config_root() / "remote-access.json"


def _write_remote_access_status(state: str, message: str, *, port: int | None = None) -> None:
    payload = {
        "version": 1,
        "state": state,
        "message": message,
        "port": port,
        "updated_at": utc_now(),
    }
    atomic_write_text(
        remote_access_status_path(),
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
    )


def _tcp_445(host: str, timeout: float = SMB_PROBE_TIMEOUT) -> bool:
    try:
        with socket.create_connection((host, 445), timeout=timeout):
            return True
    except OSError:
        return False


def _tsnet_binary() -> Path:
    return config_root() / "embedded-tailscale" / "bin" / "chatgpt-drop-tsnet"


def _tsnet_state_dir() -> Path:
    return config_root() / "tailscale" / "node"


def _tsnet_client_id_path() -> Path:
    return config_root() / "tailscale" / "client-id"


def _tsnet_client_id() -> str:
    p = _tsnet_client_id_path()
    if p.exists():
        value = "".join(ch for ch in p.read_text(encoding="utf-8", errors="replace").strip().lower() if ch.isalnum() or ch == "-")
        if value:
            return value
    value = uuid.uuid4().hex
    atomic_write_text(p, value + "\n")
    return value


def _tsnet_hostname() -> str:
    suffix = "".join(ch for ch in _tsnet_client_id() if ch.isalnum() or ch == "-")[:24]
    if not suffix:
        raise RuntimeError("embedded Tailscale client identity is invalid")
    return "chatgpt-drop-" + suffix


def _tsnet_enrollment_available() -> bool:
    return (_tsnet_state_dir() / "tailscaled.state").exists()


def _stop_tsnet_proxy() -> None:
    global _TSNET_PROCESS, _TSNET_PORT
    proc = _TSNET_PROCESS
    _TSNET_PROCESS = None
    _TSNET_PORT = None
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
    if _tsnet_enrollment_available():
        _write_remote_access_status("configured", "Remote access configured — standby")
    else:
        _write_remote_access_status("not_configured", "Remote access is not configured")


atexit.register(_stop_tsnet_proxy)


def _stop_stale_tsnet_helpers(binary: Path) -> None:
    # A core crash can leave its child proxy alive. On macOS RC13 there must be
    # only one ChatGPT Drop helper for this user, so terminate only the exact
    # product helper path before starting a replacement.
    if platform.system() != "Darwin":
        return
    try:
        subprocess.run(
            ["/usr/bin/pkill", "-TERM", "-f", str(binary)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=2,
        )
        time.sleep(0.15)
    except Exception:
        pass


def _log_tsnet_runtime_line(line: str) -> None:
    line = line.strip()
    if not line:
        return
    if line.startswith("TSNET_AUTH_"):
        logging.info("EMBEDDED TSNET %s", line)
    elif line.startswith((
        "TSNET_UP=",
        "TSNET_TARGET_PEER_",
        "TSNET_TARGET_TCP_",
        "TSNET_PROXY_",
    )):
        logging.info("EMBEDDED TSNET %s", line)


def _drain_tsnet_output(proc: subprocess.Popen[str]) -> None:
    global _TSNET_PROCESS, _TSNET_PORT
    stream = proc.stdout
    if stream is None:
        return
    try:
        for line in stream:
            _log_tsnet_runtime_line(line)
    except Exception:
        pass
    try:
        proc.wait(timeout=1)
    except Exception:
        pass
    if _TSNET_PROCESS is proc:
        _TSNET_PROCESS = None
        _TSNET_PORT = None
        if _tsnet_enrollment_available():
            _write_remote_access_status("configured", "Remote access configured — standby")
        else:
            _write_remote_access_status("not_configured", "Remote access is not configured")


def _ensure_tsnet_proxy(target: str) -> int:
    if not target:
        raise RuntimeError("Private Tailscale target not configured for this installation")
    global _TSNET_PROCESS, _TSNET_PORT

    if _TSNET_PROCESS is not None and _TSNET_PROCESS.poll() is None and _TSNET_PORT:
        return _TSNET_PORT

    _stop_tsnet_proxy()

    binary = _tsnet_binary()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise RuntimeError("embedded Tailscale helper is missing")

    _stop_stale_tsnet_helpers(binary)

    state_dir = _tsnet_state_dir()
    state_dir.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(state_dir, 0o700)
    except OSError:
        pass

    auth_key = keyring.get_password(TAILSCALE_AUTH_SERVICE, TAILSCALE_AUTH_ACCOUNT)
    if not _tsnet_enrollment_available() and not auth_key:
        _write_remote_access_status("not_configured", "Configure Tailscale from the ChatGPT Drop menu")
        raise RuntimeError("remote access not configured; use Configure Tailscale")

    env = os.environ.copy()
    if auth_key:
        env["TS_AUTHKEY"] = auth_key
    else:
        env.pop("TS_AUTHKEY", None)
        env.pop("TS_AUTH_KEY", None)

    args = [
        str(binary),
        "--mode", "proxy",
        "--state-dir", str(state_dir),
        "--hostname", _tsnet_hostname(),
        "--target", target,
        "--listen", "127.0.0.1:0",
        "--login-timeout", "60s",
        "--dial-timeout", f"{int(TAILSCALE_DIAL_TIMEOUT)}s",
        "--dial-attempts", str(TAILSCALE_DIAL_ATTEMPTS),
        "--dial-retry-delay", f"{int(TAILSCALE_DIAL_RETRY_DELAY)}s",
    ]

    _write_remote_access_status("connecting", "Connecting private remote access")
    proc = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
    )
    # Remove Python-side references to provisioning material immediately after
    # the child has inherited its environment.
    auth_key = None
    env.pop("TS_AUTHKEY", None)
    env.pop("TS_AUTH_KEY", None)

    if proc.stdout is None:
        proc.terminate()
        raise RuntimeError("embedded Tailscale helper stdout unavailable")

    sel = selectors.DefaultSelector()
    sel.register(proc.stdout, selectors.EVENT_READ)
    deadline = time.monotonic() + TAILSCALE_PROXY_START_TIMEOUT
    port: int | None = None
    last_marker = ""

    try:
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            timeout = min(1.0, max(0.0, deadline - time.monotonic()))
            events = sel.select(timeout)
            for key, _ in events:
                line = key.fileobj.readline()
                if not line:
                    continue
                line = line.strip()
                if not line:
                    continue
                _log_tsnet_runtime_line(line)
                if line.startswith(("TSNET_UP=", "TSNET_TARGET_PEER_", "TSNET_TARGET_TCP_", "TSNET_PROXY_")):
                    last_marker = line
                if line.startswith("TSNET_PROXY_READY="):
                    endpoint = line.split("=", 1)[1]
                    host, raw_port = endpoint.rsplit(":", 1)
                    if host != "127.0.0.1":
                        raise RuntimeError("embedded Tailscale proxy refused non-loopback endpoint")
                    port = int(raw_port)
                    break
            if port is not None:
                break
    finally:
        try:
            sel.unregister(proc.stdout)
        except Exception:
            pass
        sel.close()

    if port is None:
        try:
            proc.terminate()
        except Exception:
            pass
        _write_remote_access_status("error", "Remote access connection failed")
        raise RuntimeError(f"embedded Tailscale proxy did not become ready: {last_marker or 'no marker'}")

    _TSNET_PROCESS = proc
    _TSNET_PORT = port
    threading.Thread(target=_drain_tsnet_output, args=(proc,), daemon=True).start()
    _write_remote_access_status("connected", "Remote access connected", port=port)
    return port


def resolve_smb_endpoint(c: Config) -> tuple[str, int, str]:
    # FAIL CLOSED until a distinct NAS is explicitly configured.
    if not c.server or c.server == "192.0.2.123" or not c.share or not c.username:
        raise RuntimeError("Configure the NAS host, share and user before connecting")
    # Existing LAN/site-to-site VPN path is always preferred.
    if _tcp_445(c.server):
        if _TSNET_PROCESS is not None:
            _stop_tsnet_proxy()
        return c.server, 445, "LAN"

    if not c.tailscale_target:
        raise RuntimeError("No direct SMB path and private remote target is not configured")
    port = _ensure_tsnet_proxy(c.tailscale_target)
    return "127.0.0.1", port, "TAILSCALE_EMBEDDED"


def smb_session(c: Config) -> str:
    password = keyring.get_password(SERVICE, c.username)
    if not password:
        raise RuntimeError("SMB credential missing; run setup")

    selected_server, selected_port, transport = resolve_smb_endpoint(c)
    if c.server != selected_server or c.smb_port != selected_port:
        try:
            reset = getattr(smbclient, "reset_connection_cache", None)
            if callable(reset):
                reset()
        except Exception:
            pass
        c.server = selected_server
        c.smb_port = selected_port

    smbclient.register_session(
        c.server,
        username=c.username,
        password=password,
        port=c.smb_port,
        encrypt=False,
        connection_timeout=20,
    )
    logging.info("SMB TRANSPORT %s server=%s port=%d", transport, c.server, c.smb_port)
    return transport


def remote_probe(c: Config) -> None:
    # Configuration/testing must validate the embedded remote path even while
    # LAN is available; otherwise a new installation would not actually enroll.
    port = _ensure_tsnet_proxy(c.tailscale_target)
    print("RC13_REMOTE_PROBE=PASS")
    print(f"RC13_REMOTE_PROXY_PORT={port}")
    _stop_tsnet_proxy()


def tree(c: Config) -> None:
    root = Path(c.drop_dir)
    root.mkdir(parents=True, exist_ok=True)
    for cat in CATS:
        (root / cat).mkdir(exist_ok=True)


def unique_local(directory: Path, name: str) -> Path:
    candidate = directory / name
    if not candidate.exists():
        return candidate
    stem = Path(name).stem
    suffix = Path(name).suffix
    n = 1
    while True:
        candidate = directory / f"{stem} ({n}){suffix}"
        if not candidate.exists():
            return candidate
        n += 1


def remote_matches(path: str, size: int, digest: str, verify_sha: bool, port: int) -> bool:
    try:
        stat = smbclient.stat(path, port=port)
    except OSError as exc:
        if getattr(exc, "errno", None) == 2:
            return False
        raise
    if stat.st_size != size:
        raise RuntimeError(f"existing remote size mismatch: {path}")
    if verify_sha and sha_remote(path, port) != digest:
        raise RuntimeError(f"existing remote SHA-256 mismatch: {path}")
    return True


def upload_atomic(src: Path, dst: str, port: int) -> None:
    tmp = dst + f".partial-{uuid.uuid4().hex[:8]}"
    try:
        with src.open("rb") as local, smbclient.open_file(tmp, "xb", port=port) as remote:
            shutil.copyfileobj(local, remote, CHUNK)
        smbclient.rename(tmp, dst, port=port)
    except Exception:
        try:
            smbclient.remove(tmp, port=port)
        except Exception:
            pass
        raise



class StorageBackend:
    """Destination contract used by the transactional batch engine.

    vNext step 1 intentionally has only one concrete implementation:
    SMBStorageBackend. Local-folder and external-volume adapters are added in
    later steps without changing the frozen-batch engine above this contract.
    """

    kind = "abstract"
    display_name = "Storage"

    def connect(self) -> str:
        raise NotImplementedError

    def path(self, *parts: str) -> str:
        raise NotImplementedError

    def join(self, base: str, *parts: str) -> str:
        raise NotImplementedError

    def makedirs(self, path: str) -> None:
        raise NotImplementedError

    def listdir(self, path: str) -> list[str]:
        raise NotImplementedError

    def matches(self, path: str, size: int, digest: str, verify_sha: bool) -> bool:
        raise NotImplementedError

    def write_atomic(self, src: Path, dst: str) -> None:
        raise NotImplementedError

    def relative_path(self, path: str) -> str:
        raise NotImplementedError

    def describe(self) -> str:
        raise NotImplementedError


class SMBStorageBackend(StorageBackend):
    """Current proven TrueNAS/generic-SMB behavior behind StorageBackend."""

    kind = "smb_nas"
    display_name = "SMB / NAS"

    def __init__(self, config: Config) -> None:
        self.config = config

    def connect(self) -> str:
        # Preserves the accepted RC13 direct-LAN first, embedded-tsnet second
        # transport behavior and the existing Keychain SMB credential.
        return smb_session(self.config)

    def path(self, *parts: str) -> str:
        return unc(self.config, *parts)

    def join(self, base: str, *parts: str) -> str:
        return ntpath.join(base, *parts)

    def makedirs(self, path: str) -> None:
        smbclient.makedirs(path, exist_ok=True, port=self.config.smb_port)

    def listdir(self, path: str) -> list[str]:
        return smbclient.listdir(path, port=self.config.smb_port)

    def matches(self, path: str, size: int, digest: str, verify_sha: bool) -> bool:
        return remote_matches(path, size, digest, verify_sha, self.config.smb_port)

    def write_atomic(self, src: Path, dst: str) -> None:
        upload_atomic(src, dst, self.config.smb_port)

    def relative_path(self, path: str) -> str:
        return ntpath.relpath(
            path,
            rf"\\{self.config.server}\{self.config.share}",
        ).replace("\\", "/")

    def describe(self) -> str:
        return f"//{self.config.server}/{self.config.share}/{self.config.remote_root}"


def storage_backend(c: Config) -> StorageBackend:
    # vNext step 1 is deliberately behavior-preserving. The current validated
    # installation still resolves to SMB only. Later steps add profile-based
    # selection here without changing process_journal's transaction logic.
    return SMBStorageBackend(c)

def clipboard_text(batch: str, items: list[Item]) -> str:
    lines = [
        "Folosește acest protocol pentru batch:",
        "",
        "1. LOCATE FIRST. Preferă Reader/MCP și verifică imediat. Dacă nu este disponibil, verifică imediat Google Drive prin traversare directă ChatGPT Project Bridge/<categorie>/<data>/<batch>. Pentru PATH-urile care încep cu ChatGPT-Live/, elimină doar acel prefix. Identifică fișierul după nume + BYTES (+ SHA256 dacă este disponibil). În Drive, un search gol NU dovedește că fișierul lipsește.",
        "2. LOCATE RETRY. Dacă batch-ul sau fișierul nu este încă vizibil, repetă aceeași traversare directă la fiecare 30 de secunde până îl găsești, maximum 15 minute de la prima verificare. Dacă folderul batch există dar fișierul lipsește, re-listează acel folder la fiecare 30 de secunde. Folosește search global numai ca fallback când traversarea directă nu poate localiza obiectul; nu înlocui retry-urile directe cu search. După 15 minute oprește-te și spune exact unde a eșuat localizarea.",
        "3. ANALYZE AT SOURCE. Nu încărca/stoca fișierul complet în ChatGPT și nu transfera obiectul integral dacă sursa îl poate inspecta. Folosește list/find/member-info/chunk/range/read la sursă și adu în context numai membrii sau fragmentele necesare. Pentru ZIP, inspectează și citește membrii server-side când Reader-ul permite.",
        "4. FULL TRANSFER = LAST RESORT. Transferă/descarcă obiectul complet numai dacă Reader/Drive nu poate analiza formatul la sursă; spune explicit de ce a fost necesar.",
        "5. READ CONTENT, NOT METADATA. Nu deduce conținutul din nume, BYTES sau SHA256. Răspunde abia după ce ai citit conținutul relevant al fișierelor așteptate.",
        "",
        f"BATCH={batch}",
        "LOCATE_RETRY_SECONDS=30",
        "LOCATE_TIMEOUT_SECONDS=900",
        f"FILES_EXPECTED={len(items)}",
        "",
    ]
    lines += [
        f"PATH={item.relative_path} | BYTES={item.bytes} | SHA256={item.sha256}"
        for item in items
    ]
    return "\n".join(lines)


def set_clipboard(text: str) -> None:
    system = platform.system()
    if system == "Darwin" and shutil.which("pbcopy"):
        subprocess.run(["pbcopy"], input=text, text=True, check=True)
        return
    if system == "Linux":
        if shutil.which("wl-copy"):
            subprocess.run(["wl-copy"], input=text, text=True, check=True)
            return
        if shutil.which("xclip"):
            subprocess.run(
                ["xclip", "-selection", "clipboard"], input=text, text=True, check=True
            )
            return
    pyperclip.copy(text)


def status_path() -> Path:
    return config_root() / "status.json"


def last_ready_path() -> Path:
    return config_root() / "last-ready.txt"


def last_ready_meta_path() -> Path:
    return config_root() / "last-ready.json"


def device_id_path() -> Path:
    return config_root() / "device-id"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def atomic_write_text(path: Path, text: str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp-{uuid.uuid4().hex[:8]}")
    tmp.write_text(text, encoding="utf-8")
    try:
        os.chmod(tmp, mode)
    except OSError:
        pass
    os.replace(tmp, path)


def load_status() -> dict:
    p = status_path()
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_device_id() -> str:
    p = device_id_path()
    if p.exists():
        value = p.read_text(encoding="utf-8", errors="replace").strip()
        if value.startswith("dv") and len(value) == 10 and all(c in "0123456789abcdef" for c in value[2:]):
            return value
    value = "dv" + uuid.uuid4().hex[:8]
    atomic_write_text(p, value + "\n")
    return value


def set_status(
    state: str,
    message: str,
    *,
    batch: str | None = None,
    files_total: int = 0,
    files_verified: int = 0,
    error: str | None = None,
) -> None:
    data = {
        "version": 1,
        "state": state,
        "message": message,
        "device_id": get_device_id(),
        "batch": batch,
        "files_total": int(files_total),
        "files_verified": int(files_verified),
        "last_ready_available": last_ready_path().exists(),
        "error": error,
    }
    current = load_status()
    current_cmp = {k: v for k, v in current.items() if k != "updated_at"}
    if current_cmp == data:
        return
    data["updated_at"] = utc_now()
    atomic_write_text(
        status_path(),
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
    )


def write_last_ready(batch: str, items: list[Item], text: str) -> None:
    atomic_write_text(last_ready_path(), text + "\n")
    metadata = {
        "version": 1,
        "batch": batch,
        "files": len(items),
        "ready_at": utc_now(),
        "device_id": get_device_id(),
        "items": [asdict(item) for item in items],
    }
    atomic_write_text(
        last_ready_meta_path(),
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
    )


def copy_last_ready() -> None:
    p = last_ready_path()
    meta = {}
    try:
        meta = json.loads(last_ready_meta_path().read_text(encoding="utf-8"))
    except Exception:
        pass

    batch = meta.get("batch") if isinstance(meta, dict) else None
    raw_items = meta.get("items") if isinstance(meta, dict) else None
    items: list[Item] = []

    if batch and isinstance(raw_items, list):
        try:
            items = [Item(**entry) for entry in raw_items if isinstance(entry, dict)]
        except TypeError:
            items = []

    if batch and items:
        text = clipboard_text(str(batch), items)
        atomic_write_text(p, text + "\n")
        files = len(items)
    else:
        if not p.exists():
            raise RuntimeError("no completed batch message is available")
        text = p.read_text(encoding="utf-8").rstrip("\n")
        files = int(meta.get("files", 0)) if isinstance(meta, dict) else 0

    set_clipboard(text)
    set_status(
        "ready",
        f"Ready — {files} file(s). Paste into ChatGPT.",
        batch=str(batch) if batch else None,
        files_total=files,
        files_verified=files,
    )
    print("COPY_LAST_READY=PASS")
    if batch:
        print(f"BATCH={batch}")


def acknowledge_ready() -> None:
    set_status("idle", "Ready for files")
    print("READY_ACKNOWLEDGED=PASS")


def setup(c: Config) -> None:
    tree(c)
    c.save()
    get_device_id()
    password = getpass.getpass(
        f"Parola SMB pentru {c.username}@{c.server} "
        "(se salvează numai în credential store-ul OS): "
    )
    keyring.set_password(SERVICE, c.username, password)

    backend = storage_backend(c)
    backend.connect()
    root = backend.path(c.remote_root)
    backend.makedirs(root)
    for cat in CATS:
        backend.makedirs(backend.join(root, cat))
    backend.listdir(root)

    set_status("idle", "Ready for files")
    print(
        f"SETUP=PASS\nDROP_DIR={c.drop_dir}\n"
        f"REMOTE_ROOT={c.remote_root}\nPLATFORM={platform.system()}\n"
        f"DEVICE_ID={get_device_id()}\nSTORAGE_BACKEND={backend.kind}"
    )


def create_journal(paths: list[Path]) -> dict:
    device = get_device_id()
    batch = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-" + device
        + "-" + uuid.uuid4().hex[:8]
    )
    day = datetime.now().strftime("%Y-%m-%d")
    entries = []
    for src in paths:
        stat = src.stat()
        entries.append(
            {
                "local_name": src.name,
                "bytes": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
                "sha256": sha_local(src),
                "category": classify(src),
            }
        )
    journal = {
        "version": 2,
        "batch": batch,
        "day": day,
        "device_id": device,
        "entries": entries,
    }
    p = journal_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(journal, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    set_status(
        "uploading",
        f"Uploading 0/{len(entries)} file(s)",
        batch=batch,
        files_total=len(entries),
        files_verified=0,
    )
    return journal



def load_journal() -> dict | None:
    p = journal_path()
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def validate_journal_inputs(c: Config, journal: dict) -> list[Path]:
    root = Path(c.drop_dir)
    paths = []
    for entry in journal["entries"]:
        src = root / entry["local_name"]
        if not src.is_file():
            raise RuntimeError(f"frozen batch input missing: {src.name}")
        stat = src.stat()
        if stat.st_size != entry["bytes"] or stat.st_mtime_ns != entry["mtime_ns"]:
            raise RuntimeError(f"frozen batch input changed: {src.name}")
        if sha_local(src) != entry["sha256"]:
            raise RuntimeError(f"frozen batch input SHA-256 changed: {src.name}")
        paths.append(src)
    return paths


def process_journal(c: Config, journal: dict) -> list[Item]:
    batch = journal["batch"]
    entries = journal["entries"]
    backend = storage_backend(c)
    transport = backend.connect()
    set_status(
        "uploading",
        f"Uploading 0/{len(entries)} file(s) via {transport}",
        batch=batch,
        files_total=len(entries),
        files_verified=0,
    )
    paths = validate_journal_inputs(c, journal)
    day = journal["day"]
    items: list[Item] = []

    # Phase 1: every file must exist and verify at the selected destination.
    # Nothing local moves yet. This is the same accepted transaction boundary
    # as RC13; only the destination implementation is now abstracted.
    for index, (src, entry) in enumerate(zip(paths, entries, strict=True), start=1):
        category = entry["category"]
        rdir = backend.path(c.remote_root, category, day, batch)
        backend.makedirs(rdir)
        dst = backend.join(rdir, src.name)

        if not backend.matches(
            dst,
            entry["bytes"],
            entry["sha256"],
            c.verify_remote_sha256,
        ):
            backend.write_atomic(src, dst)
            if not backend.matches(
                dst,
                entry["bytes"],
                entry["sha256"],
                c.verify_remote_sha256,
            ):
                raise RuntimeError(f"destination post-upload verification failed: {src.name}")

        relative = backend.relative_path(dst)
        items.append(
            Item(
                name=src.name,
                category=category,
                relative_path=relative,
                bytes=entry["bytes"],
                sha256=entry["sha256"],
            )
        )
        logging.info("DESTINATION VERIFIED %s %s backend=%s", src.name, entry["sha256"], backend.kind)
        set_status(
            "uploading",
            f"Verified {index}/{len(entries)} file(s) via {transport}",
            batch=batch,
            files_total=len(entries),
            files_verified=index,
        )

    # Phase 2: only after the whole batch is verified do we move local inputs.
    for src, entry in zip(paths, entries, strict=True):
        local = unique_local(Path(c.drop_dir) / entry["category"], src.name)
        shutil.move(str(src), str(local))

    text = clipboard_text(batch, items)
    set_clipboard(text)
    write_last_ready(batch, items, text)
    journal_path().unlink(missing_ok=True)
    set_status(
        "ready",
        f"Ready — {len(items)} file(s). Paste into ChatGPT.",
        batch=batch,
        files_total=len(items),
        files_verified=len(items),
    )
    print(text)
    logging.info("BATCH PASS %s files=%d backend=%s", batch, len(items), backend.kind)
    return items


def process_new_batch(c: Config, paths: list[Path]) -> list[Item]:
    journal = create_journal(paths)
    return process_journal(c, journal)


def scan(root: Path) -> dict[Path, tuple[int, int]]:
    out: dict[Path, tuple[int, int]] = {}
    for p in root.iterdir():
        if p.is_file() and not p.name.startswith("."):
            try:
                stat = p.stat()
                out[p] = (stat.st_size, stat.st_mtime_ns)
            except FileNotFoundError:
                pass
    return out


def run(c: Config, *, startup_ready=None) -> None:
    tree(c)
    get_device_id()
    root = Path(c.drop_dir)
    prev: dict[Path, tuple[int, int]] = {}
    stable: dict[Path, float] = {}
    last_change = time.monotonic()
    logging.info("Agent started OS=%s root=%s device=%s", platform.system(), root, get_device_id())

    if load_status().get("state") != "ready":
        set_status("idle", "Ready for files")

    if startup_ready is not None:
        startup_ready()

    while True:
        try:
            # A frozen failed batch always resumes before accepting a new batch.
            journal = load_journal()
            if journal:
                try:
                    process_journal(c, journal)
                    prev, stable = {}, {}
                    last_change = time.monotonic()
                except Exception as exc:
                    set_status(
                        "error",
                        "Transfer failed — originals retained; retrying automatically",
                        batch=journal.get("batch"),
                        files_total=len(journal.get("entries", [])),
                        error=type(exc).__name__,
                    )
                    logging.exception("Frozen batch retry failed; no local input was moved")
                    time.sleep(5)
                continue

            now = time.monotonic()
            current = scan(root)
            changed = set(current) != set(prev)
            for p, fingerprint in current.items():
                if prev.get(p) != fingerprint:
                    stable[p] = now
                    changed = True
            for p in list(stable):
                if p not in current:
                    stable.pop(p, None)
            if changed:
                last_change = now
            prev = current

            if current:
                set_status(
                    "waiting",
                    f"Waiting for {len(current)} file(s) to finish copying",
                    files_total=len(current),
                )
            elif load_status().get("state") not in {"ready", "error"}:
                set_status("idle", "Ready for files")

            if (
                current
                and now - last_change >= c.quiet_seconds
                and all(now - stable.get(p, now) >= c.stable_seconds for p in current)
            ):
                try:
                    process_new_batch(c, sorted(current, key=lambda p: p.name.lower()))
                    prev, stable = {}, {}
                    last_change = time.monotonic()
                except Exception as exc:
                    journal = load_journal()
                    set_status(
                        "error",
                        "Transfer failed — originals retained; retrying automatically",
                        batch=journal.get("batch") if journal else None,
                        files_total=len(journal.get("entries", [])) if journal else len(current),
                        error=type(exc).__name__,
                    )
                    logging.exception(
                        "Batch failed; frozen journal retained and originals remain in drop root"
                    )
                    time.sleep(5)
            time.sleep(POLL)
        except KeyboardInterrupt:
            return
        except Exception as exc:
            set_status("error", "Agent error — retrying automatically", error=type(exc).__name__)
            logging.exception("Agent loop error")
            time.sleep(5)



def install_autostart() -> None:
    system = platform.system()
    exe = sys.executable
    script = str(Path(__file__).resolve())

    if system == "Darwin":
        p = Path.home() / "Library/LaunchAgents/com.stefanalmare.chatgpt-drop.plist"
        p.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "Label": "com.stefanalmare.chatgpt-drop",
            "ProgramArguments": [exe, script, "run"],
            "RunAtLoad": True,
            "KeepAlive": True,
            "ProcessType": "Background",
        }
        with p.open("wb") as f:
            plistlib.dump(payload, f)
        uid = os.getuid()
        domain = f"gui/{uid}"
        subprocess.run(["launchctl", "bootout", domain, str(p)], check=False)
        subprocess.run(["launchctl", "bootstrap", domain, str(p)], check=True)
        print(f"AUTOSTART=MACOS_LAUNCHAGENT\nAUTOSTART_FILE={p}")
    elif system == "Windows":
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(
                key,
                "ChatGPT Drop",
                0,
                winreg.REG_SZ,
                f'"{exe}" "{script}" run',
            )
        print("AUTOSTART=WINDOWS_HKCU_RUN")
    elif system == "Linux":
        p = Path.home() / ".config/systemd/user/chatgpt-drop.service"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(
            "[Unit]\n"
            "Description=ChatGPT Drop\n"
            "After=graphical-session.target\n\n"
            "[Service]\n"
            f'ExecStart="{exe}" "{script}" run\n'
            "Restart=always\n"
            "RestartSec=5\n\n"
            "[Install]\n"
            "WantedBy=default.target\n",
            encoding="utf-8",
        )
        subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
        subprocess.run(
            ["systemctl", "--user", "enable", "--now", "chatgpt-drop.service"], check=True
        )
        print(f"AUTOSTART=LINUX_SYSTEMD_USER\nAUTOSTART_FILE={p}")
    else:
        raise RuntimeError(f"Unsupported OS {system}")


def status(c: Config) -> None:
    backend = storage_backend(c)
    print(
        f"OS={platform.system()}\nDESKTOP={desktop()}\nDROP_DIR={c.drop_dir}\n"
        f"CONFIG={cfg_path()}\nLOG={log_path()}\nSTATUS={status_path()}\n"
        f"DEVICE_ID={get_device_id()}"
    )
    print(
        "CREDENTIAL_PRESENT="
        + ("YES" if keyring.get_password(SERVICE, c.username) else "NO")
    )
    print(f"STORAGE_BACKEND={backend.kind}")
    print(f"REMOTE={backend.describe()}")
    print("ACTIVE_BATCH=" + ("YES" if journal_path().exists() else "NO"))
    current = load_status()
    print("STATE=" + str(current.get("state", "unknown")))
    if current.get("batch"):
        print("BATCH=" + str(current["batch"]))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command",
        choices=[
            "setup",
            "run",
            "once",
            "status",
            "install-autostart",
            "copy-last",
            "ack-ready",
            "remote-probe",
        ],
    )
    args = parser.parse_args()
    setup_logging()
    config = Config.load()

    if args.command == "setup":
        setup(config)
    elif args.command == "run":
        run(config)
    elif args.command == "once":
        tree(config)
        journal = load_journal()
        if journal:
            try:
                process_journal(config, journal)
            except Exception as exc:
                set_status(
                    "error",
                    "Transfer failed — originals retained",
                    batch=journal.get("batch"),
                    files_total=len(journal.get("entries", [])),
                    error=type(exc).__name__,
                )
                raise
        else:
            paths = sorted(scan(Path(config.drop_dir)), key=lambda p: p.name.lower())
            if not paths:
                if load_status().get("state") != "ready":
                    set_status("idle", "Ready for files")
                print("DROP_ROOT_EMPTY=YES")
            else:
                process_new_batch(config, paths)
    elif args.command == "status":
        status(config)
    elif args.command == "copy-last":
        copy_last_ready()
    elif args.command == "ack-ready":
        acknowledge_ready()
    elif args.command == "remote-probe":
        remote_probe(config)
    else:
        install_autostart()



if __name__ == "__main__":
    main()

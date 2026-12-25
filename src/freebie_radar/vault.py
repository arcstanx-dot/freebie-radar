"""Offline encrypted vault for claimed freebie credentials.

Local only: the vault file never leaves the user's machine, is excluded
from git, and the password is set by the user and never stored. It stores
API keys / claim records the user pastes in themselves. It must NOT store
website login passwords for auto-login claiming (red line).

Crypto: if the optional `cryptography` package is installed
(`pip install freebie-radar[vault]`) we use Fernet (AES-128-CBC + HMAC)
with a PBKDF2-HMAC-SHA256 derived key. Otherwise a stdlib fallback:
PBKDF2-HMAC-SHA256 (600k iterations), separate encryption/MAC keys
derived from the master key, HMAC-SHA256 counter-mode keystream +
encrypt-then-MAC. The fallback is honestly labelled in the file header;
prefer the cryptography extra for audited primitives. Vaults written by
the v1 stdlib scheme (single key for stream+MAC) still decrypt.

Writes are atomic (0600 temp file in the same directory + os.replace)
and add_entry holds a cross-process file lock across load-modify-save,
so a crash or a second process cannot truncate or silently overwrite
the vault.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import tempfile
from contextlib import contextmanager
from datetime import date
from pathlib import Path

ITERATIONS = 600_000
_STDLIB_V2 = "stdlib-hmac-stream-v2(pbkdf2-sha256) - prefer freebie-radar[vault]"
_STDLIB_V1_PREFIX = "stdlib-hmac-stream("


def default_vault_path() -> Path:
    env = os.environ.get("FREEBIE_VAULT_PATH")
    if env:
        return Path(env)
    return Path.home() / ".freebie-radar" / "vault.json"


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS, dklen=32)


def _subkey(master: bytes, label: bytes) -> bytes:
    return hmac.new(master, label, hashlib.sha256).digest()


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = b""
    counter = 0
    while len(out) < length:
        out += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    return out[:length]


def _encrypt(password: str, plaintext: bytes) -> dict:
    if not password:
        raise ValueError("金库密码不能为空")
    salt, nonce = os.urandom(16), os.urandom(16)
    master = _derive(password, salt)
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        enc_key = _subkey(master, b"freebie-radar vault enc v2")
        mac_key = _subkey(master, b"freebie-radar vault mac v2")
        stream = _keystream(enc_key, nonce, len(plaintext))
        ct = bytes(a ^ b for a, b in zip(plaintext, stream))
        mac = hmac.new(mac_key, b"mac" + nonce + ct, hashlib.sha256).hexdigest()
        return {"cipher": _STDLIB_V2, "salt": salt.hex(), "nonce": nonce.hex(),
                "ciphertext": base64.b64encode(ct).decode(), "mac": mac}
    token = Fernet(base64.urlsafe_b64encode(master)).encrypt(plaintext)
    return {"cipher": "fernet(pbkdf2-sha256)", "salt": salt.hex(),
            "nonce": nonce.hex(), "ciphertext": token.decode(), "mac": ""}


def _decrypt(password: str, blob: dict) -> bytes:
    if not isinstance(blob, dict):
        raise ValueError("金库文件损坏：blob 不是对象")
    cipher = blob.get("cipher", "")
    try:
        salt, nonce = bytes.fromhex(blob["salt"]), bytes.fromhex(blob["nonce"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("金库文件损坏：salt/nonce 缺失或非法") from exc
    master = _derive(password, salt)
    if isinstance(cipher, str) and cipher.startswith("fernet"):
        try:
            from cryptography.fernet import Fernet, InvalidToken
        except ImportError as exc:
            raise ValueError(
                "该金库用 Fernet 加密，本机缺少 cryptography 包；"
                "安装 freebie-radar[vault] 后再打开") from exc
        try:
            return Fernet(base64.urlsafe_b64encode(master)).decrypt(
                str(blob.get("ciphertext", "")).encode())
        except InvalidToken as exc:
            raise ValueError("wrong vault password") from exc
    if cipher == _STDLIB_V2:
        enc_key = _subkey(master, b"freebie-radar vault enc v2")
        mac_key = _subkey(master, b"freebie-radar vault mac v2")
    elif isinstance(cipher, str) and cipher.startswith(_STDLIB_V1_PREFIX):
        enc_key = mac_key = master  # v1 legacy: single key, read-only compat
    else:
        raise ValueError(f"金库文件损坏：未知 cipher {cipher!r}")
    try:
        ct = base64.b64decode(str(blob.get("ciphertext", "")), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("金库文件损坏：ciphertext 不是合法 base64") from exc
    mac = hmac.new(mac_key, b"mac" + nonce + ct, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(mac, str(blob.get("mac", ""))):
        raise ValueError("wrong vault password or corrupted vault")
    stream = _keystream(enc_key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, stream))


def load_vault(path: Path, password: str) -> list[dict]:
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        entries = json.loads(_decrypt(password, payload["blob"]).decode())
    except ValueError:
        raise
    except (KeyError, TypeError, UnicodeDecodeError) as exc:
        raise ValueError(f"金库文件损坏，无法解析: {path}") from exc
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ValueError("金库文件损坏：条目不是对象列表")
    return entries


def save_vault(path: Path, password: str, entries: list[dict]) -> None:
    if not password:
        raise ValueError("金库密码不能为空")
    parent_existed = path.parent.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not parent_existed:
        try:
            path.parent.chmod(0o700)
        except OSError:
            pass
    blob = _encrypt(password, json.dumps(entries, ensure_ascii=False).encode())
    payload = {"version": 1, "note": "Local encrypted vault. Never upload or commit.",
               "blob": blob}
    data = json.dumps(payload, indent=2).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent),
                                    prefix=path.name + ".", suffix=".tmp")
    try:
        if hasattr(os, "fchmod"):  # POSIX; Windows relies on profile ACLs
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    try:
        path.chmod(0o600)
    except OSError:
        pass  # temp file was already created 0600; replace preserves it


@contextmanager
def _vault_lock(path: Path):
    """Cross-process lock around load-modify-save (best effort per OS)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + ".lock")
    fh = open(lock_path, "a+b")
    try:
        try:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        except ImportError:
            try:
                import msvcrt

                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
            except (ImportError, OSError):
                pass
        yield
    finally:
        try:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except (ImportError, OSError):
            pass
        fh.close()


def validate_entry_dates(entry: dict) -> None:
    for field in ("expiry", "keepalive_by"):
        value = entry.get(field)
        if value:
            try:
                date.fromisoformat(str(value))
            except ValueError as exc:
                raise ValueError(
                    f"{entry.get('name', '?')}: {field} 不是合法日期 "
                    f"{value!r}（应为 YYYY-MM-DD）") from exc


def add_entry(path: Path, password: str, entry: dict) -> list[dict]:
    if not entry.get("name"):
        raise ValueError("金库条目缺少 name")
    validate_entry_dates(entry)
    with _vault_lock(path):
        entries = load_vault(path, password)
        entries = [e for e in entries if e.get("name") != entry["name"]]
        entries.append(entry)
        save_vault(path, password, entries)
    return entries


def mask(secret: str) -> str:
    return "****" + secret[-4:] if len(secret) > 4 else "****"


def expiring_entries(entries: list[dict], within_days: int = 30,
                     today: date | None = None) -> list[dict]:
    today = today or date.today()
    out = []
    for e in entries:
        validate_entry_dates(e)
        for field, label in (("expiry", "expiry"), ("keepalive_by", "keepalive")):
            if e.get(field):
                days = (date.fromisoformat(e[field]) - today).days
                if days <= within_days:
                    out.append({**e, "due_kind": label, "days_left": days})
    return sorted(out, key=lambda e: e["days_left"])

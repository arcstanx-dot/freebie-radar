"""Offline encrypted vault for claimed freebie credentials.

Local only: the vault file never leaves the user's machine, is excluded
from git, and the password is set by the user and never stored. It stores
API keys / claim records the user pastes in themselves. It must NOT store
website login passwords for auto-login claiming (red line).

Crypto: if the optional `cryptography` package is installed
(`pip install freebie-radar[vault]`) we use Fernet (AES-128-CBC + HMAC)
with a PBKDF2-HMAC-SHA256 derived key. Otherwise a stdlib fallback:
PBKDF2-HMAC-SHA256 (600k iterations) + HMAC-SHA256 counter-mode keystream
+ encrypt-then-MAC. The fallback is honestly labelled in the file header;
prefer the cryptography extra for audited primitives.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from datetime import date
from pathlib import Path

ITERATIONS = 600_000


def default_vault_path() -> Path:
    env = os.environ.get("FREEBIE_VAULT_PATH")
    if env:
        return Path(env)
    return Path.home() / ".freebie-radar" / "vault.json"


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS, dklen=32)


def _keystream(key: bytes, nonce: bytes, length: int) -> bytes:
    out = b""
    counter = 0
    while len(out) < length:
        out += hmac.new(key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest()
        counter += 1
    return out[:length]


def _encrypt(password: str, plaintext: bytes) -> dict:
    salt, nonce = os.urandom(16), os.urandom(16)
    key = _derive(password, salt)
    try:
        from cryptography.fernet import Fernet

        token = Fernet(base64.urlsafe_b64encode(key)).encrypt(plaintext)
        return {"cipher": "fernet(pbkdf2-sha256)", "salt": salt.hex(),
                "nonce": nonce.hex(), "ciphertext": token.decode(), "mac": ""}
    except ImportError:
        stream = _keystream(key, nonce, len(plaintext))
        ct = bytes(a ^ b for a, b in zip(plaintext, stream))
        mac = hmac.new(key, b"mac" + nonce + ct, hashlib.sha256).hexdigest()
        return {"cipher": "stdlib-hmac-stream(pbkdf2-sha256) - prefer freebie-radar[vault]",
                "salt": salt.hex(), "nonce": nonce.hex(),
                "ciphertext": base64.b64encode(ct).decode(), "mac": mac}


def _decrypt(password: str, blob: dict) -> bytes:
    salt, nonce = bytes.fromhex(blob["salt"]), bytes.fromhex(blob["nonce"])
    key = _derive(password, salt)
    if blob["cipher"].startswith("fernet"):
        from cryptography.fernet import Fernet, InvalidToken

        try:
            return Fernet(base64.urlsafe_b64encode(key)).decrypt(blob["ciphertext"].encode())
        except InvalidToken as exc:
            raise ValueError("wrong vault password") from exc
    ct = base64.b64decode(blob["ciphertext"])
    mac = hmac.new(key, b"mac" + nonce + ct, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(mac, blob["mac"]):
        raise ValueError("wrong vault password or corrupted vault")
    stream = _keystream(key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, stream))


def load_vault(path: Path, password: str) -> list[dict]:
    if not path.exists():
        return []
    blob = json.loads(path.read_text(encoding="utf-8"))
    return json.loads(_decrypt(password, blob["blob"]).decode())


def save_vault(path: Path, password: str, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    blob = _encrypt(password, json.dumps(entries, ensure_ascii=False).encode())
    payload = {"version": 1, "note": "Local encrypted vault. Never upload or commit.",
               "blob": blob}
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass


def add_entry(path: Path, password: str, entry: dict) -> list[dict]:
    entries = load_vault(path, password)
    entries = [e for e in entries if e["name"] != entry["name"]]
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
        for field, label in (("expiry", "expiry"), ("keepalive_by", "keepalive")):
            if e.get(field):
                days = (date.fromisoformat(e[field]) - today).days
                if days <= within_days:
                    out.append({**e, "due_kind": label, "days_left": days})
    return sorted(out, key=lambda e: e["days_left"])

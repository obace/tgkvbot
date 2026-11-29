import base64
import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict
from threading import Lock

TOKEN_TTL_SECONDS = 7 * 24 * 3600  # 7 days

# Simple in-memory rate limiter for login attempts
_login_attempts: dict[str, list[float]] = defaultdict(list)
_login_lock = Lock()
MAX_LOGIN_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 300


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if stored_hash.startswith("pbkdf2_sha256$"):
        parts = stored_hash.split("$", 2)
        if len(parts) != 3:
            return False
        _, salt, hex_digest = parts
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
        return hmac.compare_digest(dk.hex(), hex_digest)
    # Fallback for legacy werkzeug pbkdf2:sha256 hashes if migrating from old DB
    if stored_hash.startswith("pbkdf2:sha256:") or stored_hash.startswith("scrypt:"):
        try:
            from werkzeug.security import check_password_hash
            return check_password_hash(stored_hash, password)
        except Exception:
            return False
    return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(secret: str, subject: str = "admin", ttl: int = TOKEN_TTL_SECONDS) -> str:
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64url_encode(
        json.dumps({"sub": subject, "exp": int(time.time()) + ttl}, separators=(",", ":")).encode()
    )
    signing_input = f"{header}.{payload}".encode()
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def verify_access_token(token: str, secret: str) -> dict | None:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode()
        expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(expected_sig, _b64url_decode(sig_b64)):
            return None
        payload = json.loads(_b64url_decode(payload_b64))
        if payload.get("exp", 0) < time.time():
            return None
        return payload
    except Exception:
        return None


def check_login_rate_limit(client_ip: str) -> bool:
    """Returns True if allowed, False if rate-limited."""
    now = time.time()
    with _login_lock:
        attempts = [t for t in _login_attempts[client_ip] if now - t < LOGIN_WINDOW_SECONDS]
        _login_attempts[client_ip] = attempts
        return len(attempts) < MAX_LOGIN_ATTEMPTS


def record_failed_login(client_ip: str) -> None:
    now = time.time()
    with _login_lock:
        _login_attempts[client_ip].append(now)


def clear_login_attempts(client_ip: str) -> None:
    with _login_lock:
        _login_attempts.pop(client_ip, None)

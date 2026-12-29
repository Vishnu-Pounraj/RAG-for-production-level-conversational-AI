import base64
import hashlib
import hmac
import json
import logging
import os
import time
from typing import Any

logger = logging.getLogger(__name__)
_DEV_FALLBACK_WARNED = False


def hash_passcode(passcode: str) -> str:
    """Hash a user passcode/PIN with PBKDF2-HMAC-SHA256 and a random 16-byte salt."""
    raw = str(passcode or "").strip()
    if not raw:
        raise ValueError("Passcode cannot be empty.")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256${salt.hex()}${digest.hex()}"


def verify_passcode(passcode: str, stored_hash: str) -> bool:
    """Timing-safe verification of a user passcode/PIN against a stored PBKDF2 hash."""
    raw = str(passcode or "").strip()
    encoded = str(stored_hash or "").strip()
    if not raw or not encoded:
        return False
    parts = encoded.split("$")
    if len(parts) != 3 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        salt = bytes.fromhex(parts[1])
        expected = bytes.fromhex(parts[2])
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", raw.encode("utf-8"), salt, 120_000)
    return hmac.compare_digest(actual, expected)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


def _get_jwt_secret() -> bytes:
    global _DEV_FALLBACK_WARNED
    explicit = os.getenv("JWT_SECRET", "").strip()
    if explicit:
        return explicit.encode("utf-8")
    seed = (
        os.getenv("ADMIN_PASSCODE", "").strip()
        or os.getenv("GROQ_API_KEY", "").strip()
        or "lms-rag-local-dev-jwt-secret-change-in-prod"
    )
    if not _DEV_FALLBACK_WARNED:
        _DEV_FALLBACK_WARNED = True
        logger.warning("JWT_SECRET is not set; deriving temporary signing secret for dev use.")
    derived = hashlib.sha256(f"lms_jwt::{seed}".encode("utf-8")).hexdigest()
    return derived.encode("utf-8")


def create_access_token(
    user_id: str,
    role: str = "student",
    name: str = "",
    expires_minutes: int | None = None,
) -> tuple[str, int]:
    """Sign an HS256 JWT containing user_id, role, name, issued-at, and expiration claims."""
    ttl_min = expires_minutes if expires_minutes is not None else int(os.getenv("JWT_EXPIRE_MINUTES", "1440"))
    ttl_sec = max(60, ttl_min * 60)
    now = int(time.time())

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": str(user_id).strip(),
        "role": "admin" if str(role).strip().lower() == "admin" else "student",
        "name": str(name or "").strip(),
        "iat": now,
        "exp": now + ttl_sec,
    }

    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest()
    s_b64 = _b64url_encode(sig)
    return f"{h_b64}.{p_b64}.{s_b64}", ttl_sec


def decode_access_token(token: str) -> dict[str, Any]:
    """Verify an HS256 JWT signature and expiration; return decoded payload or raise ValueError."""
    raw = str(token or "").strip()
    parts = raw.split(".")
    if len(parts) != 3:
        raise ValueError("Invalid token format.")
    h_b64, p_b64, s_b64 = parts

    try:
        header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        sig = _b64url_decode(s_b64)
    except Exception as exc:
        raise ValueError("Malformed authentication token.") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise ValueError("Unsupported token algorithm.")
    if not isinstance(payload, dict) or not payload.get("sub"):
        raise ValueError("Invalid token subject.")

    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    expected_sig = hmac.new(_get_jwt_secret(), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(sig, expected_sig):
        raise ValueError("Invalid token signature.")

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or int(exp) < int(time.time()):
        raise ValueError("Authentication token has expired.")

    return payload

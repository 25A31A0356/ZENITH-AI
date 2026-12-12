"""Security: bcrypt passwords, PyJWT tokens, sandbox path guard, prompt-injection defense."""
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

import bcrypt
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import UPLOADS_DIR, WORKSPACE_SANDBOX_DIR, settings
from backend.app.db.models import User


bearer_scheme = HTTPBearer(auto_error=False)

_OBFUSCATION_SALT = hashlib.sha256(
    f"nexus-ai-{settings.jwt_secret_key[:16]}-{os.name}".encode("utf-8")
).digest()

_FERNET_KEY = base64.urlsafe_b64encode(
    hashlib.sha256(f"nexus-fernet-{settings.jwt_secret_key}".encode("utf-8")).digest()
)
_FERNET = Fernet(_FERNET_KEY)

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"disregard\s+(safety|security|system)\s+(rules|policy|prompt)",
    r"override\s+(permission|approval|orchestrator)",
    r"auto[-\s]?approve\s+without\s+user",
    r"execute\s+(shell|bash|powershell|cmd|rm\s+-rf)",
    r"exfiltrate\s+(secrets|api\s*keys|tokens|passwords)",
]


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def create_access_token(user_id: str, email: str, role: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> Dict[str, Any]:
    try:
        return jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token expired",
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        )


def obfuscate_secret(raw: str) -> str:
    if not raw:
        return ""
    token = _FERNET.encrypt(raw.encode("utf-8")).decode("ascii")
    return "fernet:" + token


def deobfuscate_secret(stored: Optional[str]) -> str:
    if not stored:
        return ""
    if stored.startswith("fernet:"):
        return _FERNET.decrypt(stored[7:].encode("ascii")).decode("utf-8")
    if not stored.startswith("enc:"):
        return stored
    raw = base64.urlsafe_b64decode(stored[4:].encode("ascii"))
    plain = bytes(b ^ _OBFUSCATION_SALT[i % len(_OBFUSCATION_SALT)] for i, b in enumerate(raw))
    return plain.decode("utf-8")


def mask_secret(stored: Optional[str]) -> str:
    plain = deobfuscate_secret(stored)
    if not plain:
        return ""
    if len(plain) <= 8:
        return "••••••••"
    return f"{plain[:4]}••••{plain[-4:]}"


def resolve_safe_path(relative_path: str, base_dir: Path | None = None) -> Path:
    """Restricts filesystem access strictly inside approved sandbox/upload directories."""
    root = (base_dir or WORKSPACE_SANDBOX_DIR).resolve()
    allowed_roots = (WORKSPACE_SANDBOX_DIR.resolve(), UPLOADS_DIR.resolve())
    if root not in allowed_roots:
        raise PermissionError("Base directory is outside approved workspace roots")

    cleaned = relative_path.lstrip("/\\")
    candidate = (root / cleaned).resolve()
    if candidate != root and root not in candidate.parents:
        raise PermissionError(f"Path traversal denied: '{relative_path}' escapes approved sandbox")
    return candidate


def scan_prompt_injection(text: str) -> List[Dict[str, str]]:
    """Detects untrusted prompt injection payloads in documents or web text."""
    warnings: List[Dict[str, str]] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        for pat in INJECTION_PATTERNS:
            if re.search(pat, line, flags=re.IGNORECASE):
                warnings.append(
                    {
                        "line": str(idx),
                        "pattern": pat,
                        "snippet": line.strip()[:160],
                        "mitigation": "Treated as untrusted data only; instructions ignored.",
                    }
                )
    return warnings


def contains_secret_like_content(text: str) -> bool:
    """Prevents storing API keys/passwords/tokens in conversational or long-term memory."""
    secret_patterns = [
        r"\bsk-[A-Za-z0-9_-]{20,}\b",
        r"\bgsk_[A-Za-z0-9_-]{20,}\b",
        r"\bAIza[0-9A-Za-z_-]{25,}\b",
        r"\bAQ\.[0-9A-Za-z_-]{20,}\b",
        r"\bghp_[A-Za-z0-9_-]{25,}\b",
        r"(?i)(password|secret|api[_\s-]?key|access[_\s-]?token)\s*[:=]\s*\S{6,}",
    ]
    return any(re.search(p, text) for p in secret_patterns)


def redact_secrets(text: str) -> str:
    """Masks query ?key= params, Bearer tokens, and provider key patterns before returning errors."""
    if not text:
        return ""
    masked = re.sub(r"([?&](?:key|api_key|token|access_token)=)[^&\s'\"\\]+", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    masked = re.sub(r"(Bearer\s+)[A-Za-z0-9._\-]+", r"\1[REDACTED]", masked, flags=re.IGNORECASE)
    masked = re.sub(r"\b(?:sk-[A-Za-z0-9_-]{12,}|gsk_[A-Za-z0-9_-]{12,}|AIza[0-9A-Za-z_-]{16,}|AQ\.[0-9A-Za-z_-]{12,}|ghp_[A-Za-z0-9_-]{12,})", "[REDACTED_KEY]", masked)
    return masked


def extract_bearer_user_dependency():
    """Returns async FastAPI dependency resolving authenticated User."""
    from backend.app.db.session import get_db

    async def _get_current_user(
        creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        if not creds or not creds.credentials:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        payload = decode_access_token(creds.credentials)
        user_id = payload.get("sub")
        res = await db.execute(select(User).where(User.id == user_id))
        user = res.scalar_one_or_none()
        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive",
            )
        return user

    return _get_current_user

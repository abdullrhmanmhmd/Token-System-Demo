"""Demo credentials and signed bearer tokens.

Replace get_current_user in an integrating application with its own verified
principal dependency. Never trust a browser-supplied user ID.
"""

from datetime import datetime, timedelta, timezone
from contextlib import closing
import hashlib
import hmac
import secrets
from uuid import uuid4

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
import jwt

from .db import connect, utc_now


bearer_scheme = HTTPBearer(auto_error=False)
service_scheme = APIKeyHeader(name="X-Service-Key", auto_error=False)


def password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310_000)
    return f"pbkdf2_sha256$310000${salt.hex()}${digest.hex()}"


def password_verify(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(candidate, bytes.fromhex(digest_hex))
    except (ValueError, TypeError):
        return False


def create_access_token(user_id: str, secret: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": user_id, "iat": now, "exp": now + timedelta(hours=8), "iss": "token-system-demo", "aud": "token-api"},
        secret,
        algorithm="HS256",
    )


def get_current_user(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Bearer token required", headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = jwt.decode(credentials.credentials, request.app.state.settings.jwt_secret, algorithms=["HS256"], issuer="token-system-demo", audience="token-api")
        user_id = claims.get("sub")
        if not isinstance(user_id, str) or not user_id:
            raise jwt.InvalidTokenError("Missing subject")
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired bearer token", headers={"WWW-Authenticate": "Bearer"}) from None
    with closing(connect(request.app.state.settings.database_path)) as connection:
        if connection.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is None:
            raise HTTPException(status_code=401, detail="Unknown user")
    return user_id


def require_service(request: Request, x_service_key: str | None = Depends(service_scheme)) -> None:
    expected = request.app.state.settings.service_api_key
    if x_service_key is None or not hmac.compare_digest(x_service_key, expected):
        raise HTTPException(status_code=403, detail="Service credential required")


def register_user(connection, email: str, password: str) -> str:
    user_id = str(uuid4())
    connection.execute(
        "INSERT INTO users(id,email,password_hash,auth_source,created_at) VALUES(?,?,?,?,?)",
        (user_id, email, password_hash(password), "demo", utc_now()),
    )
    return user_id


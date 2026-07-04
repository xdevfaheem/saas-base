from itsdangerous import URLSafeTimedSerializer
from pwdlib import PasswordHash

from app.core.config import settings

password_hash = PasswordHash.recommended()

# stateless HMAC-signed payloads, diffed by salt
_serializer = URLSafeTimedSerializer(settings.SECRET_KEY)


def _make(email: str, salt: str) -> str:
    return _serializer.dumps(email, salt=salt)


def _decode(token: str, salt: str, max_age: int) -> str:
    # raises SignatureExpired or BadSignature on failure
    return _serializer.loads(token, salt=salt, max_age=max_age)


_SALT_VERIFY = "email-verify"
_SALT_RESET = "password-reset"


def make_verify_token(email: str) -> str:
    return _make(email, _SALT_VERIFY)


def decode_verify_token(token: str) -> str:
    return _decode(token, _SALT_VERIFY, settings.EMAIL_VERIFY_EXPIRE_HOURS * 3600)


def make_reset_token(email: str) -> str:
    return _make(email, _SALT_RESET)


def decode_reset_token(token: str) -> str:
    return _decode(token, _SALT_RESET, settings.EMAIL_RESET_EXPIRE_HOURS * 3600)


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)

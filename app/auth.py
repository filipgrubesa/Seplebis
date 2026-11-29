import secrets
import string
import bcrypt
import os
from dotenv import load_dotenv
load_dotenv()

MAX_BCRYPT_PASSWORD_BYTES = 72
MIN_JWT_SECRET_BYTES = 32


def _load_jwt_secret() -> str:
    secret = os.getenv("JWT_SECRET")
    if not secret or len(secret.encode("utf-8")) < MIN_JWT_SECRET_BYTES:
        raise RuntimeError(
            f"JWT_SECRET must be set and at least {MIN_JWT_SECRET_BYTES} bytes long."
        )
    return secret


_JWT_SECRET = _load_jwt_secret()

def genuser(length: int):
    chars: str = string.ascii_letters
    username: str = "".join(secrets.choice(chars) for _ in range(length))
    return username

def genpass(length: int):
    chars: str = string.ascii_letters + string.digits + string.punctuation
    password: str = "".join(secrets.choice(chars) for _ in range (length))
    return password

def hashpass(password:str, rounds=12) -> bytes:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > MAX_BCRYPT_PASSWORD_BYTES:
        raise ValueError("Password exceeds bcrypt 72-byte limit.")
    pw = bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=rounds))
    return pw

def checkpass(password:str, hashed_password:bytes) -> bool:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > MAX_BCRYPT_PASSWORD_BYTES:
        return False
    return bcrypt.checkpw(password_bytes, hashed_password)

def getkey() -> str:
    return _JWT_SECRET
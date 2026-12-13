import os
import json
import hmac
import hashlib
import secrets
import base64
import time


SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY",
    "development-secret-change-before-deployment"
)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)

    hashed = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt.encode(),
        600000
    )

    return salt + "$" + hashed.hex()


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, original_hash = stored_hash.split("$")

        new_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode(),
            salt.encode(),
            600000
        ).hex()

        return hmac.compare_digest(new_hash, original_hash)
    except ValueError:
        return False


def create_access_token(user_id: int, role: str) -> str:
    header = {"alg": "HS256", "typ": "JWT"}

    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": int(time.time()) + 3600
    }

    def encode(data):
        raw = json.dumps(data, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    encoded_header = encode(header)
    encoded_payload = encode(payload)

    message = f"{encoded_header}.{encoded_payload}"

    signature = hmac.new(
        SECRET_KEY.encode(),
        message.encode(),
        hashlib.sha256
    ).digest()

    encoded_signature = (
        base64.urlsafe_b64encode(signature)
        .rstrip(b"=")
        .decode()
    )

    return f"{message}.{encoded_signature}"


def verify_access_token(token: str):
    try:
        header, payload, signature = token.split(".")

        message = f"{header}.{payload}"

        expected = hmac.new(
            SECRET_KEY.encode(),
            message.encode(),
            hashlib.sha256
        ).digest()

        expected_signature = (
            base64.urlsafe_b64encode(expected)
            .rstrip(b"=")
            .decode()
        )

        if not hmac.compare_digest(signature, expected_signature):
            return None

        decoded = base64.urlsafe_b64decode(
            payload + "=" * (-len(payload) % 4)
        )

        data = json.loads(decoded)

        if data["exp"] < time.time():
            return None

        return data

    except (ValueError, KeyError, TypeError):
        return None
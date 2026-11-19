import base64
import hashlib
import hmac

from cryptography.fernet import Fernet
from app.core.config import settings


def staff_cipher(password_hash: str) -> Fernet:
    # Bind the encrypted copy to this specific salted hash and server secret.
    key = hmac.digest(settings.SECRET_KEY.encode(), b'staff-password-v1\0' + password_hash.encode(), hashlib.sha256)
    return Fernet(base64.urlsafe_b64encode(key))

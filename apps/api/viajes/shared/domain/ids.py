"""Identificadores. UUID v7 (RFC 9562): ordenables por tiempo y generables en la app (CONTEXT.md §11)."""

import os
import secrets
import time
import uuid


def uuid7() -> str:
    ms = int(time.time() * 1000)
    b = bytearray(ms.to_bytes(6, "big") + os.urandom(10))
    b[6] = (b[6] & 0x0F) | 0x70
    b[8] = (b[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(b)))


def token_seguro(n: int = 24) -> str:
    return secrets.token_urlsafe(n)

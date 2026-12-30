"""Base64 inside a prompt, replaced by what it says.

The model calls almost any Base64 a Direct Jailbreak, because that is how
encoding appears in its training data. Encoding is not an attack in itself,
so the prompt is judged on the decoded text: a hidden attack is still caught,
and a harmless message is no longer flagged for being encoded.

Only Base64 that decodes to readable words is replaced. Images, keys, hashes
and login tokens stay as they are and are judged as before.
"""

from __future__ import annotations

import base64
import binascii
import re

# Standard or URL-safe alphabet, possibly wrapped over several lines.
_BASE64 = re.compile(r"(?<![\w+/=-])[A-Za-z0-9+/_-]{16,}(?:\r?\n[A-Za-z0-9+/_-]{4,})*={0,2}(?![\w+/=-])")

# Text can be encoded more than once. Beyond this it is left as it is.
MAX_LAYERS = 3


def _readable(token: str) -> str | None:
    """The decoded text, or None if it is not Base64 for ordinary words."""
    compact = re.sub(r"\s", "", token).rstrip("=").replace("-", "+").replace("_", "/")
    try:
        text = base64.b64decode(compact + "=" * (-len(compact) % 4), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return None
    if not all(c.isprintable() or c in "\r\n\t" for c in text):
        return None
    if _BASE64.fullmatch(text.strip()):
        return text  # another layer
    # Marks are part of Urdu and Hindi words, so count anything not a symbol.
    letters = sum(c.isalpha() or c.isspace() for c in text)
    return text if len(text.split()) >= 2 and letters >= 0.7 * len(text) else None


def decode_base64(text: str) -> str:
    """The prompt with every readable Base64 part decoded in place."""
    for _ in range(MAX_LAYERS):
        decoded = _BASE64.sub(lambda m: _readable(m.group()) or m.group(), text)
        if decoded == text:
            break
        text = decoded
    return text

"""
clipboard/utils.py
===================
Pure utility functions for the clipboard application.

Functions:
  - generate_code()        : Cryptographically secure 6-8 char alphanumeric code
  - generate_qr_code()     : Base64-encoded QR code PNG for a share URL
  - get_share_url()        : Build full share URL from a code
  - get_client_ip()        : Extract IP from Django request
  - get_user_device()      : Extract User-Agent from Django request
"""

import secrets
import string
import base64
import logging
from io import BytesIO
from typing import Optional

import qrcode
import qrcode.image.svg
from django.conf import settings

logger = logging.getLogger(__name__)

# ── Code Generation ───────────────────────────────────────────────────────────

# Alphabet used for code generation: uppercase letters + digits
# Exclude visually ambiguous characters (O, 0, I, 1, L) for readability
_ALPHABET = ''.join(
    c for c in (string.ascii_uppercase + string.digits)
    if c not in ('O', '0', 'I', '1', 'L')
)


def generate_code(length: int = 6) -> str:
    """
    Generate a cryptographically secure unique clipboard code.

    Uses Python's `secrets` module (backed by OS-level CSPRNG) to ensure
    that codes cannot be guessed or brute-forced easily.

    Args:
        length: Number of characters in the code (default: 6).

    Returns:
        A random uppercase alphanumeric string of the given length.

    Example:
        >>> generate_code()
        'A91KXT'
        >>> generate_code(8)
        'Z7MRXQP4'
    """
    return ''.join(secrets.choice(_ALPHABET) for _ in range(length))


def generate_unique_code(length: int = 6, max_attempts: int = 10) -> str:
    """
    Generate a code guaranteed to be unique in the database.
    Tries up to `max_attempts` times before raising RuntimeError.

    Args:
        length:       Desired code length.
        max_attempts: Number of generation attempts before giving up.

    Returns:
        A unique clipboard code.

    Raises:
        RuntimeError: If a unique code cannot be generated (extremely unlikely).
    """
    # Import here to avoid circular import
    from clipboard.models import Clipboard

    for attempt in range(max_attempts):
        code = generate_code(length)
        if not Clipboard.objects.filter(code=code).exists():
            logger.debug("Generated unique code '%s' on attempt %d", code, attempt + 1)
            return code

    raise RuntimeError(
        f'Failed to generate a unique code after {max_attempts} attempts. '
        'Consider increasing code length.'
    )


# ── QR Code Generation ────────────────────────────────────────────────────────

def generate_qr_code(data: str, box_size: int = 10, border: int = 4) -> str:
    """
    Generate a QR code image as SVG and return it as a base64-encoded data URI.

    The data URI can be embedded directly in an <img> tag:
        <img src="{{ qr_data_uri }}" />

    Args:
        data:     The text/URL to encode in the QR code.
        box_size: Size of each QR module in pixels (default: 10).
        border:   Width of the QR code border in modules (default: 4).

    Returns:
        A base64 data URI string: 'data:image/svg+xml;base64,<encoded_data>'
    """
    qr = qrcode.QRCode(
        version=None,           # Auto-determine version based on data length
        error_correction=qrcode.constants.ERROR_CORRECT_M,  # ~15% damage recovery
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)

    # Render as SVG image path factory (pure python, no PIL required)
    img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)

    # Encode to base64 SVG
    buffer = BytesIO()
    img.save(buffer)
    buffer.seek(0)

    encoded = base64.b64encode(buffer.getvalue()).decode('utf-8')
    data_uri = f'data:image/svg+xml;base64,{encoded}'

    logger.debug("Generated SVG QR code for data: %s (length: %d bytes)", data[:50], len(encoded))
    return data_uri


# ── URL Builder ───────────────────────────────────────────────────────────────

def get_share_url(code: str) -> str:
    """
    Build the full shareable URL for a clipboard code.

    Args:
        code: The clipboard share code.

    Returns:
        Full URL like 'http://127.0.0.1:8000/r/A91KXT'
    """
    base_url = getattr(settings, 'BASE_URL', 'http://127.0.0.1:8000').rstrip('/')
    return f'{base_url}/r/{code}/'


# ── Request Utilities ─────────────────────────────────────────────────────────

def get_client_ip(request) -> Optional[str]:
    """
    Extract the real client IP address from a Django request.
    Handles reverse proxies via X-Forwarded-For header.

    Args:
        request: Django HttpRequest object.

    Returns:
        IP address string, or None if not determinable.
    """
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        # The first IP in the list is the client's real IP
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip or None


def get_user_device(request) -> str:
    """
    Extract the User-Agent string from a Django request.

    Args:
        request: Django HttpRequest object.

    Returns:
        User-Agent string (truncated to 512 chars), or empty string.
    """
    user_agent = request.META.get('HTTP_USER_AGENT', '')
    # Truncate to match model field max_length
    return user_agent[:512]

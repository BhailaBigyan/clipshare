"""
clipboard/validators.py
========================
Custom Django/DRF validators for clipboard data.

Validators:
  - validate_content_size   : Ensures content does not exceed MAX_CONTENT_SIZE_MB
  - validate_code_format    : Validates the code is alphanumeric, 6-8 chars
  - validate_password_strength : Basic password strength validation
"""

import re
import logging
from django.conf import settings
from django.core.exceptions import ValidationError

logger = logging.getLogger(__name__)


def validate_content_size(value: str) -> None:
    """
    Validates that the clipboard content does not exceed the configured
    maximum size (default: 1 MB = 1,048,576 bytes).

    Args:
        value: The clipboard text content to validate.

    Raises:
        ValidationError: If the content exceeds the size limit.
    """
    max_size_mb = getattr(settings, 'MAX_CONTENT_SIZE_MB', 1)
    max_bytes = max_size_mb * 1024 * 1024  # Convert MB to bytes

    content_bytes = len(value.encode('utf-8'))

    if content_bytes > max_bytes:
        raise ValidationError(
            f'Content is too large. Maximum allowed size is {max_size_mb} MB '
            f'({max_bytes:,} bytes). Your content is {content_bytes:,} bytes.'
        )


def validate_code_format(value: str) -> None:
    """
    Validates that the clipboard code:
      - Is between 6 and 10 characters long
      - Contains only uppercase alphanumeric characters (A-Z, 0-9)

    Args:
        value: The share code to validate.

    Raises:
        ValidationError: If the code format is invalid.
    """
    pattern = re.compile(r'^[A-Z0-9]{6,10}$')
    if not pattern.match(value):
        raise ValidationError(
            'Code must be 6-10 uppercase alphanumeric characters (A-Z, 0-9).'
        )


def validate_password_not_empty(value: str) -> None:
    """
    If a password is provided, ensure it is at least 4 characters long.
    This is for clipboard passwords, not user account passwords.

    Args:
        value: The plaintext password.

    Raises:
        ValidationError: If the password is too short.
    """
    if value and len(value) < 4:
        raise ValidationError(
            'Clipboard password must be at least 4 characters long.'
        )


def validate_file_size(file_obj) -> None:
    """
    Validates that the uploaded file does not exceed the maximum allowed size (5 MB).

    Args:
        file_obj: The file object to validate.

    Raises:
        ValidationError: If the file size is too large.
    """
    max_size_mb = 5
    max_bytes = max_size_mb * 1024 * 1024

    if file_obj.size > max_bytes:
        raise ValidationError(
            f'File is too large. Maximum allowed size is {max_size_mb} MB '
            f'({max_bytes:,} bytes). Your file is {file_obj.size:,} bytes.'
        )

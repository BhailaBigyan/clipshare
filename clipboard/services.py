"""
clipboard/services.py
======================
Business logic layer for clipboard operations.

Separating business logic from views keeps views thin and logic testable.

Services:
  ClipboardService
    - create()           : Create a new clipboard entry
    - retrieve()         : Fetch clipboard by code (handles expiry + views + delete_after_read)
    - delete()           : Delete a clipboard by code
    - update()           : Update an existing clipboard
    - verify_password()  : Check plaintext password against stored hash
"""

import logging
import bcrypt
from datetime import timedelta
from typing import Optional, Dict, Any

from django.utils import timezone
from django.db import transaction

from clipboard.models import Clipboard
from clipboard.utils import generate_unique_code, generate_qr_code, get_share_url

logger = logging.getLogger(__name__)


class ClipboardNotFoundError(Exception):
    """Raised when a clipboard with the given code does not exist."""
    pass


class ClipboardExpiredError(Exception):
    """Raised when the requested clipboard has expired."""
    pass


class ClipboardPasswordError(Exception):
    """Raised when an incorrect password is provided."""
    pass


class ClipboardService:
    """
    Encapsulates all business logic for clipboard operations.

    Usage:
        result = ClipboardService.create(content="Hello World", expiry_minutes=60)
        clipboard = ClipboardService.retrieve(code="A91KXT")
    """

    # ── Create ────────────────────────────────────────────────────────────────

    @staticmethod
    @transaction.atomic
    def create(
        content: str = '',
        expiry_minutes: int = 60,
        delete_after_read: bool = False,
        password: str = '',
        ip_address: Optional[str] = None,
        device: str = '',
        user=None,
        file=None,
    ) -> Dict[str, Any]:
        """
        Create a new clipboard entry.

        Steps:
          1. Generate a unique cryptographic code
          2. Hash the password (if provided) using bcrypt
          3. Calculate expiry timestamp
          4. Save to database
          5. Generate QR code + share URL

        Args:
            content:           Clipboard text (max 1 MB enforced by serializer).
            expiry_minutes:    0 = never, otherwise minutes until expiry.
            delete_after_read: Auto-delete after first read.
            password:          Optional plaintext password (will be hashed).
            ip_address:        Sender's IP address.
            device:            Sender's User-Agent string.
            user:              Django User instance (optional, for history).
            file:              Optional file/image object.

        Returns:
            Dict with keys: clipboard, share_url, qr_code_data_uri
        """
        # ── Generate unique code ────────────────────────────
        code = generate_unique_code(length=6)

        # ── Hash password if provided ───────────────────────
        hashed_password = ''
        if password:
            hashed_password = bcrypt.hashpw(
                password.encode('utf-8'),
                bcrypt.gensalt()
            ).decode('utf-8')

        # ── Calculate expiry time ───────────────────────────
        expires_at = None
        if expiry_minutes and expiry_minutes > 0:
            expires_at = timezone.now() + timedelta(minutes=expiry_minutes)

        # ── Handle file details ─────────────────────────────
        file_name = ''
        file_size = 0
        if file:
            file_name = file.name
            file_size = file.size

        # ── Create database record ──────────────────────────
        clipboard = Clipboard.objects.create(
            code=code,
            content=content,
            password=hashed_password,
            expires_at=expires_at,
            delete_after_read=delete_after_read,
            ip_address=ip_address,
            device=device,
            user=user,
            file=file,
            file_name=file_name,
            file_size=file_size,
        )

        # ── Generate share URL + QR code ────────────────────
        share_url = get_share_url(code)
        qr_code_data_uri = generate_qr_code(share_url)

        logger.info(
            "Created clipboard [%s] — expires: %s, delete_after_read: %s, file: %s",
            code, expires_at, delete_after_read, file_name
        )

        return {
            'clipboard': clipboard,
            'share_url': share_url,
            'qr_code_data_uri': qr_code_data_uri,
        }

    # ── Retrieve ──────────────────────────────────────────────────────────────

    @staticmethod
    @transaction.atomic
    def retrieve(
        code: str,
        password: str = '',
    ) -> Clipboard:
        """
        Retrieve a clipboard by its code.

        Handles:
          - Not-found (ClipboardNotFoundError)
          - Expiry checking (ClipboardExpiredError)
          - Password verification (ClipboardPasswordError)
          - View counter increment
          - delete_after_read auto-deletion

        Args:
            code:     The 6-8 char share code.
            password: Optional plaintext password for protected clipboards.

        Returns:
            The Clipboard instance.

        Raises:
            ClipboardNotFoundError: If no clipboard with this code exists.
            ClipboardExpiredError:  If the clipboard has expired.
            ClipboardPasswordError: If password is wrong.
        """
        try:
            clipboard = Clipboard.objects.get(code=code.upper())
        except Clipboard.DoesNotExist:
            logger.warning("Clipboard not found for code: %s", code)
            raise ClipboardNotFoundError(f'No clipboard found with code: {code}')

        # ── Check expiry ────────────────────────────────────
        if clipboard.is_expired():
            logger.info("Clipboard [%s] has expired", code)
            raise ClipboardExpiredError('This clipboard has expired and is no longer available.')

        # ── Check password ──────────────────────────────────
        if clipboard.is_password_protected():
            if not password:
                raise ClipboardPasswordError('This clipboard is password-protected.')
            if not ClipboardService.verify_password(password, clipboard.password):
                logger.warning("Wrong password attempt for clipboard [%s]", code)
                raise ClipboardPasswordError('Incorrect password.')

        # ── Increment view counter ──────────────────────────
        clipboard.increment_views()

        # ── Auto-delete after first read ────────────────────
        if clipboard.delete_after_read:
            logger.info("Clipboard [%s] — delete_after_read: deleting", code)
            # We have the data; now delete it
            clipboard_copy = clipboard
            clipboard.delete()
            return clipboard_copy  # Return the copy before deletion

        logger.debug("Retrieved clipboard [%s] (views: %d)", code, clipboard.views)
        return clipboard

    # ── Delete ────────────────────────────────────────────────────────────────

    @staticmethod
    def delete(code: str) -> bool:
        """
        Delete a clipboard by code.

        Args:
            code: The share code of the clipboard to delete.

        Returns:
            True if deleted, False if not found.
        """
        deleted_count, _ = Clipboard.objects.filter(code=code.upper()).delete()
        if deleted_count > 0:
            logger.info("Deleted clipboard [%s]", code)
            return True
        return False

    # ── Update ────────────────────────────────────────────────────────────────

    @staticmethod
    @transaction.atomic
    def update(code: str, data: Dict[str, Any]) -> Clipboard:
        """
        Update an existing clipboard's content or settings.

        Args:
            code: The share code.
            data: Dictionary of fields to update.

        Returns:
            Updated Clipboard instance.

        Raises:
            ClipboardNotFoundError: If no clipboard with this code exists.
        """
        try:
            clipboard = Clipboard.objects.get(code=code.upper())
        except Clipboard.DoesNotExist:
            raise ClipboardNotFoundError(f'No clipboard found with code: {code}')

        # Update allowed fields
        updatable_fields = ['content', 'delete_after_read']
        for field in updatable_fields:
            if field in data:
                setattr(clipboard, field, data[field])

        # Handle expiry update
        if 'expiry_minutes' in data:
            minutes = data['expiry_minutes']
            if minutes and minutes > 0:
                clipboard.expires_at = timezone.now() + timedelta(minutes=minutes)
            else:
                clipboard.expires_at = None

        # Handle password update
        if 'password' in data and data['password']:
            clipboard.password = bcrypt.hashpw(
                data['password'].encode('utf-8'),
                bcrypt.gensalt()
            ).decode('utf-8')

        clipboard.save()
        logger.info("Updated clipboard [%s]", code)
        return clipboard

    # ── Password Verification ─────────────────────────────────────────────────

    @staticmethod
    def verify_password(plaintext: str, hashed: str) -> bool:
        """
        Verify a plaintext password against a stored bcrypt hash.

        Args:
            plaintext: The password to check.
            hashed:    The stored bcrypt hash.

        Returns:
            True if the password matches, False otherwise.
        """
        try:
            return bcrypt.checkpw(
                plaintext.encode('utf-8'),
                hashed.encode('utf-8')
            )
        except Exception as e:
            logger.error("Password verification error: %s", e)
            return False

    # ── Cleanup ───────────────────────────────────────────────────────────────

    @staticmethod
    def cleanup_expired() -> int:
        """
        Delete all expired clipboards from the database.
        Intended for use in a management command or scheduled task.

        Returns:
            Number of deleted clipboards.
        """
        now = timezone.now()
        deleted_count, _ = Clipboard.objects.filter(
            expires_at__isnull=False,
            expires_at__lt=now,
        ).delete()
        logger.info("Cleanup: deleted %d expired clipboards", deleted_count)
        return deleted_count


from clipboard.models import Feedback

class FeedbackService:
    """
    Business logic layer for user feedback.
    """
    @staticmethod
    def create(
        name: str,
        email: str,
        subject: str,
        message: str,
        ip_address: Optional[str] = None,
    ) -> Feedback:
        """
        Create a new feedback record.
        """
        feedback = Feedback.objects.create(
            name=name,
            email=email,
            subject=subject,
            message=message,
            ip_address=ip_address,
        )
        logger.info("Created feedback entry from %s", name)
        return feedback

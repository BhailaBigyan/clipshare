"""
clipboard/models.py
====================
Defines the Clipboard database model.

Fields:
  - id            : Auto-generated primary key (BigInt)
  - code          : Unique 6-8 character share code (indexed)
  - content       : The clipboard text (up to 1 MB)
  - password      : Bcrypt-hashed password (optional)
  - views         : How many times the clipboard was retrieved
  - created_at    : Timestamp of creation
  - expires_at    : Nullable expiry timestamp (None = never expire)
  - delete_after_read : Boolean — auto-delete on first retrieval
  - ip_address    : Sender's IP address (optional, for analytics)
  - device        : User-agent string of sender (optional)
  - user          : FK to User (optional, for clipboard history)
"""

import logging
from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

logger = logging.getLogger(__name__)


class Clipboard(models.Model):
    """
    Represents a single clipboard entry.

    The `code` field is what users share — either directly or via QR.
    `expires_at=None` means the clipboard never expires.
    `delete_after_read=True` causes automatic deletion after the first view.
    """

    # ── Expiry Choices ────────────────────────────────────────────────────────
    EXPIRY_CHOICES = [
        (5,     '5 Minutes'),
        (10,    '10 Minutes'),
        (30,    '30 Minutes'),
        (60,    '1 Hour'),
        (1440,  '1 Day'),
        (0,     'Never'),
    ]

    # ── Core Fields ───────────────────────────────────────────────────────────
    code = models.CharField(
        max_length=10,
        unique=True,
        db_index=True,
        help_text='Unique 6-8 character share code (auto-generated)',
    )
    content = models.TextField(
        blank=True,
        default='',
        help_text='Clipboard content (max 1 MB)',
    )
    password = models.CharField(
        max_length=128,
        blank=True,
        default='',
        help_text='Bcrypt-hashed password for protected clipboards',
    )

    # ── File / Image Transfer Fields ──────────────────────────────────────────
    file = models.FileField(
        upload_to='uploads/%Y/%m/%d/',
        blank=True,
        null=True,
        help_text='Uploaded file or image',
    )
    file_name = models.CharField(
        max_length=255,
        blank=True,
        default='',
        help_text='Original name of the uploaded file',
    )
    file_size = models.PositiveIntegerField(
        default=0,
        help_text='Size of the file in bytes',
    )

    # ── Statistics ────────────────────────────────────────────────────────────
    views = models.PositiveIntegerField(
        default=0,
        help_text='Number of times this clipboard was retrieved',
    )

    # ── Timestamps ───────────────────────────────────────────────────────────
    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text='When the clipboard was created',
    )
    expires_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text='When the clipboard expires (null = never)',
    )

    # ── Behavior Flags ────────────────────────────────────────────────────────
    delete_after_read = models.BooleanField(
        default=False,
        help_text='If True, the clipboard is deleted after the first read',
    )

    # ── Metadata ─────────────────────────────────────────────────────────────
    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
        help_text="Sender's IP address (optional)",
    )
    device = models.CharField(
        max_length=512,
        blank=True,
        default='',
        help_text='User-agent string of the sender (optional)',
    )

    # ── Optional User Association ─────────────────────────────────────────────
    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='clipboards',
        help_text='Logged-in user who created this (optional)',
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Clipboard'
        verbose_name_plural = 'Clipboards'
        indexes = [
            models.Index(fields=['code']),
            models.Index(fields=['expires_at']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"Clipboard [{self.code}] — created {self.created_at:%Y-%m-%d %H:%M}"

    # ── Business Logic Helpers ────────────────────────────────────────────────

    def is_expired(self) -> bool:
        """Return True if the clipboard has passed its expiry time."""
        if self.expires_at is None:
            return False
        return timezone.now() > self.expires_at

    def is_password_protected(self) -> bool:
        """Return True if this clipboard requires a password."""
        return bool(self.password)

    def has_file(self) -> bool:
        """Return True if this clipboard has an uploaded file/image."""
        return bool(self.file)

    def is_image(self) -> bool:
        """Return True if the uploaded file is an image."""
        if not self.file:
            return False
        name = self.file_name.lower()
        return name.endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp', '.svg', '.bmp'))

    def increment_views(self) -> None:
        """
        Atomically increment the view counter.
        Uses F() expression to avoid race conditions.
        """
        from django.db.models import F
        Clipboard.objects.filter(pk=self.pk).update(views=F('views') + 1)
        self.refresh_from_db(fields=['views'])
        logger.debug("Clipboard [%s] views incremented to %d", self.code, self.views)


class Feedback(models.Model):
    """
    Represents website feedback sent by users.
    """
    name = models.CharField(max_length=100)
    email = models.EmailField()
    subject = models.CharField(max_length=200)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Feedback'
        verbose_name_plural = 'Feedback Entries'

    def __str__(self):
        return f"Feedback from {self.name} — {self.subject}"


# ── Django Signals for cleanup ───────────────────────────────────────────────
from django.db.models.signals import post_delete
from django.dispatch import receiver

@receiver(post_delete, sender=Clipboard)
def delete_file_on_clipboard_delete(sender, instance, **kwargs):
    """
    Deletes the associated file from disk when a Clipboard object is deleted.
    """
    if instance.file:
        import os
        try:
            if os.path.isfile(instance.file.path):
                os.remove(instance.file.path)
                logger.info("Deleted file %s from disk", instance.file.path)
        except Exception as e:
            logger.error("Failed to delete file %s from disk: %s", instance.file, e)

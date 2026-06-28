"""
clipboard/tests.py
===================
Production-quality unit test suite for ClipShare application.

Covers:
  - Model attributes and custom methods
  - Input validators (content size, password length, code format)
  - Clipboard service methods (create, retrieve, delete, update, cleanup)
  - REST API views (Create and Detail endpoints)
"""

from datetime import timedelta
from django.test import TestCase, Client
from django.utils import timezone
from django.urls import reverse
from django.core.exceptions import ValidationError
from django.contrib.auth.models import User

from rest_framework import status
from rest_framework.test import APITestCase

from clipboard.models import Clipboard
from clipboard.validators import validate_content_size, validate_code_format
from clipboard.services import (
    ClipboardService,
    ClipboardNotFoundError,
    ClipboardExpiredError,
    ClipboardPasswordError,
)


# ══════════════════════════════════════════════════════════════
# 1. VALIDATORS TESTS
# ══════════════════════════════════════════════════════════════

class ValidatorTests(TestCase):
    """Test custom validation functions."""

    def test_content_size_validator_valid(self):
        """Content below 1MB should pass validation."""
        try:
            validate_content_size("Hello World")
        except ValidationError:
            self.fail("validate_content_size raised ValidationError unexpectedly!")

    def test_content_size_validator_too_large(self):
        """Content exceeding the limit should raise ValidationError."""
        # 1MB is 1,048,576 bytes. Let's create a string slightly larger.
        large_content = "A" * (1 * 1024 * 1024 + 10)
        with self.assertRaises(ValidationError):
            validate_content_size(large_content)

    def test_code_format_validator_valid(self):
        """Valid alphanumeric codes of length 6-10 should pass."""
        for code in ["A91KXT", "CLIP1234", "Z7MRXQP4"]:
            try:
                validate_code_format(code)
            except ValidationError:
                self.fail(f"validate_code_format raised ValidationError for '{code}' unexpectedly!")

    def test_code_format_validator_invalid(self):
        """Codes with lowercase, invalid chars, or wrong length should raise ValidationError."""
        for code in ["a91kxt", "A91KX", "CLIPSHARE123", "A91-KT"]:
            with self.assertRaises(ValidationError):
                validate_code_format(code)


# ══════════════════════════════════════════════════════════════
# 2. MODEL & SERVICE TESTS
# ══════════════════════════════════════════════════════════════

class ClipboardServiceTests(TestCase):
    """Test business logic methods implemented in ClipboardService."""

    def test_create_clipboard_success(self):
        """Create a clipboard with default expiration and verify returned dictionary."""
        res = ClipboardService.create(content="Test content", expiry_minutes=30)
        self.assertIn('clipboard', res)
        self.assertIn('share_url', res)
        self.assertIn('qr_code_data_uri', res)

        clip = res['clipboard']
        self.assertEqual(clip.content, "Test content")
        self.assertEqual(len(clip.code), 6)
        self.assertFalse(clip.is_expired())
        self.assertFalse(clip.delete_after_read)
        self.assertIsNotNone(clip.expires_at)

    def test_create_clipboard_never_expires(self):
        """Create a clipboard with never expiring configuration."""
        res = ClipboardService.create(content="No expiry", expiry_minutes=0)
        clip = res['clipboard']
        self.assertIsNone(clip.expires_at)

    def test_create_clipboard_password_protected(self):
        """Create password protected clipboard and verify bcrypt hashing is applied."""
        res = ClipboardService.create(content="Secrets", password="my_secure_password")
        clip = res['clipboard']
        self.assertTrue(clip.is_password_protected())
        self.assertNotEqual(clip.password, "my_secure_password")
        # Verify using service helper
        self.assertTrue(ClipboardService.verify_password("my_secure_password", clip.password))
        self.assertFalse(ClipboardService.verify_password("wrong_password", clip.password))

    def test_retrieve_clipboard_success(self):
        """Retrieve active clipboard successfully and increment views."""
        res = ClipboardService.create(content="Hello", expiry_minutes=10)
        code = res['clipboard'].code

        retrieved = ClipboardService.retrieve(code)
        self.assertEqual(retrieved.content, "Hello")
        self.assertEqual(retrieved.views, 1)

    def test_retrieve_clipboard_not_found(self):
        """Requesting non-existent clipboard raises ClipboardNotFoundError."""
        with self.assertRaises(ClipboardNotFoundError):
            ClipboardService.retrieve("NONEXS")

    def test_retrieve_clipboard_expired(self):
        """Expired clipboard retrieval raises ClipboardExpiredError."""
        res = ClipboardService.create(content="Soon gone", expiry_minutes=5)
        clip = res['clipboard']

        # Artificially set expires_at in the past
        clip.expires_at = timezone.now() - timedelta(minutes=1)
        clip.save()

        with self.assertRaises(ClipboardExpiredError):
            ClipboardService.retrieve(clip.code)

        # Verify it remains in DB (to be cleaned up by command / cron)
        self.assertTrue(Clipboard.objects.filter(code=clip.code).exists())

    def test_retrieve_clipboard_delete_after_read(self):
        """Delete after read clipboards are deleted instantly upon retrieval."""
        res = ClipboardService.create(content="Self destruct", delete_after_read=True)
        clip = res['clipboard']

        retrieved = ClipboardService.retrieve(clip.code)
        self.assertEqual(retrieved.content, "Self destruct")

        # Verify it is deleted from DB
        self.assertFalse(Clipboard.objects.filter(code=clip.code).exists())

    def test_retrieve_password_protected_errors(self):
        """Accessing password protected clipboard without or with incorrect password raises error."""
        res = ClipboardService.create(content="Protected", password="pass")
        code = res['clipboard'].code

        # Attempt 1: No password
        with self.assertRaises(ClipboardPasswordError) as ctx:
            ClipboardService.retrieve(code)
        self.assertEqual(str(ctx.exception), "This clipboard is password-protected.")

        # Attempt 2: Incorrect password
        with self.assertRaises(ClipboardPasswordError) as ctx:
            ClipboardService.retrieve(code, password="wrong")
        self.assertEqual(str(ctx.exception), "Incorrect password.")

    def test_cleanup_expired_command(self):
        """Cleanup task successfully purges expired entries from DB."""
        # Create one active, one never expiring, one expired
        c1 = ClipboardService.create(content="Active", expiry_minutes=10)['clipboard']
        c2 = ClipboardService.create(content="Never", expiry_minutes=0)['clipboard']
        c3 = ClipboardService.create(content="Expired", expiry_minutes=5)['clipboard']

        c3.expires_at = timezone.now() - timedelta(minutes=1)
        c3.save()

        deleted = ClipboardService.cleanup_expired()
        self.assertEqual(deleted, 1)

        self.assertTrue(Clipboard.objects.filter(code=c1.code).exists())
        self.assertTrue(Clipboard.objects.filter(code=c2.code).exists())
        self.assertFalse(Clipboard.objects.filter(code=c3.code).exists())


# ══════════════════════════════════════════════════════════════
# 3. REST API ENDPOINTS TESTS
# ══════════════════════════════════════════════════════════════

class ClipboardAPITests(APITestCase):
    """Test Clipboard REST API endpoints."""

    def test_api_create_clipboard(self):
        """POST to create endpoint returns 201 and payload metadata."""
        url = reverse('clipboard_api:create')
        data = {
            'content': 'API text content',
            'expiry_minutes': 30,
            'delete_after_read': True,
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('clipboard', response.data)
        self.assertIn('share_url', response.data)
        self.assertIn('qr_code_data_uri', response.data)

        # Confirm DB creation
        code = response.data['clipboard']['code']
        self.assertTrue(Clipboard.objects.filter(code=code).exists())

    def test_api_retrieve_clipboard(self):
        """GET details endpoint retrieves the clipboard or fails accordingly."""
        clip = ClipboardService.create(content='API Hello', expiry_minutes=10)['clipboard']
        url = reverse('clipboard_api:detail', kwargs={'code': clip.code})

        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['clipboard']['content'], 'API Hello')

    def test_api_patch_clipboard(self):
        """PATCH endpoint updates existing fields."""
        clip = ClipboardService.create(content='Original Content', expiry_minutes=60)['clipboard']
        url = reverse('clipboard_api:detail', kwargs={'code': clip.code})

        update_data = {'content': 'Updated Content', 'delete_after_read': True}
        response = self.client.patch(url, update_data, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['content'], 'Updated Content')
        self.assertTrue(response.data['delete_after_read'])

    def test_api_delete_clipboard(self):
        """DELETE endpoint successfully deletes the entry."""
        clip = ClipboardService.create(content='To delete', expiry_minutes=10)['clipboard']
        url = reverse('clipboard_api:detail', kwargs={'code': clip.code})

        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Clipboard.objects.filter(code=clip.code).exists())


# ══════════════════════════════════════════════════════════════
# 4. FILE TRANSFER & FEEDBACK SYSTEM TESTS
# ══════════════════════════════════════════════════════════════

from django.core.files.uploadedfile import SimpleUploadedFile
from clipboard.models import Feedback
from clipboard.services import FeedbackService

class FileAndFeedbackTests(TestCase):
    """Test file upload handling and feedback creation."""

    def test_create_clipboard_with_file(self):
        """Create a clipboard with a simulated file upload."""
        file_data = b"Hello, this is a test file."
        uploaded_file = SimpleUploadedFile("test_file.txt", file_data, content_type="text/plain")

        res = ClipboardService.create(
            content="Text alongside file",
            expiry_minutes=15,
            file=uploaded_file
        )

        clip = res['clipboard']
        self.assertTrue(clip.has_file())
        self.assertEqual(clip.file_name, "test_file.txt")
        self.assertEqual(clip.file_size, len(file_data))
        self.assertFalse(clip.is_image())

        # Clean up file from disk
        clip.delete()

    def test_create_clipboard_with_image(self):
        """Verify is_image helper identifies image file extensions."""
        img_file = SimpleUploadedFile("test_pic.png", b"image-bytes", content_type="image/png")
        res = ClipboardService.create(file=img_file)
        clip = res['clipboard']
        self.assertTrue(clip.is_image())
        clip.delete()

    def test_feedback_service_creation(self):
        """Submit feedback using service layer and verify DB entry."""
        feedback = FeedbackService.create(
            name="Alice",
            email="alice@example.com",
            subject="Bug Report",
            message="Found a minor UI bug.",
            ip_address="127.0.0.1"
        )

        self.assertEqual(Feedback.objects.count(), 1)
        self.assertEqual(feedback.name, "Alice")
        self.assertEqual(feedback.subject, "Bug Report")
        self.assertEqual(feedback.ip_address, "127.0.0.1")

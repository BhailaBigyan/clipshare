"""
clipboard/admin.py
===================
Django Admin configuration for the Clipboard model.

Features:
  - List view with code, creation date, expiry, views, delete_after_read
  - Search by code and content
  - Filter by expired status and delete_after_read
  - Custom action to delete expired clipboards
  - Statistics display
"""

import logging
from django.contrib import admin
from django.utils import timezone
from django.utils.html import format_html
from django.db.models import Count
from clipboard.models import Clipboard, Feedback

logger = logging.getLogger(__name__)


@admin.register(Clipboard)
class ClipboardAdmin(admin.ModelAdmin):
    """
    Admin interface for Clipboard model.

    Provides:
      - Rich list display with color-coded expiry status
      - Full-text search on code and content
      - Filter sidebar for key fields
      - Bulk action to delete expired clipboards
      - Read-only audit fields
    """

    # ── List Display ──────────────────────────────────────────────────────────
    list_display = [
        'code',
        'content_preview',
        'file_preview',
        'views',
        'created_at',
        'expiry_status',
        'delete_after_read',
        'is_password_protected_display',
        'ip_address',
    ]

    # ── Search Fields ─────────────────────────────────────────────────────────
    search_fields = ['code', 'content', 'file_name', 'ip_address']

    # ── Filters ───────────────────────────────────────────────────────────────
    list_filter = [
        'delete_after_read',
        'created_at',
        'expires_at',
    ]

    # ── Ordering ──────────────────────────────────────────────────────────────
    ordering = ['-created_at']

    # ── Read-only Fields ──────────────────────────────────────────────────────
    readonly_fields = [
        'code', 'views', 'created_at', 'ip_address', 'device', 'user', 'file_name', 'file_size',
    ]

    # ── Detail View Fieldsets ─────────────────────────────────────────────────
    fieldsets = [
        ('Clipboard Content', {
            'fields': ['code', 'content', 'file', 'file_name', 'file_size', 'password'],
        }),
        ('Settings', {
            'fields': ['expires_at', 'delete_after_read'],
        }),
        ('Statistics', {
            'fields': ['views', 'created_at'],
            'classes': ['collapse'],
        }),
        ('Metadata', {
            'fields': ['ip_address', 'device', 'user'],
            'classes': ['collapse'],
        }),
    ]

    # ── Custom Actions ────────────────────────────────────────────────────────
    actions = ['delete_expired_clipboards']

    @admin.action(description='Delete selected expired clipboards')
    def delete_expired_clipboards(self, request, queryset):
        """Admin action: delete all clipboards that have passed their expiry time."""
        now = timezone.now()
        expired = queryset.filter(expires_at__isnull=False, expires_at__lt=now)
        count = expired.count()
        expired.delete()
        self.message_user(request, f'Successfully deleted {count} expired clipboard(s).')
        logger.info("Admin deleted %d expired clipboards", count)

    # ── Custom Display Methods ────────────────────────────────────────────────

    @admin.display(description='Content Preview')
    def content_preview(self, obj: Clipboard) -> str:
        """Show first 80 characters of content in list view."""
        preview = obj.content[:80]
        if len(obj.content) > 80:
            preview += '…'
        return preview or "-"

    @admin.display(description='File')
    def file_preview(self, obj: Clipboard) -> str:
        """Display basic info and link for uploaded file."""
        if obj.file:
            size_kb = obj.file_size / 1024
            size_str = f"{size_kb:.1f} KB" if size_kb < 1024 else f"{size_kb/1024:.1f} MB"
            return format_html(
                '<a href="{}" target="_blank">📄 {}</a> ({})',
                obj.file.url,
                obj.file_name[:20] + ('…' if len(obj.file_name) > 20 else ''),
                size_str
            )
        return "-"

    @admin.display(description='Expiry Status')
    def expiry_status(self, obj: Clipboard) -> str:
        """Color-coded expiry status badge."""
        if obj.expires_at is None:
            return format_html(
                '<span style="color: #6c757d; font-weight: bold;">Never</span>'
            )
        if obj.is_expired():
            return format_html(
                '<span style="color: #dc3545; font-weight: bold;">Expired ✗</span>'
            )
        # Calculate remaining time
        remaining = obj.expires_at - timezone.now()
        total_secs = int(remaining.total_seconds())
        if total_secs < 3600:
            time_str = f'{total_secs // 60}m remaining'
        elif total_secs < 86400:
            time_str = f'{total_secs // 3600}h remaining'
        else:
            time_str = f'{total_secs // 86400}d remaining'

        return format_html(
            '<span style="color: #28a745; font-weight: bold;">Active — {}</span>',
            time_str
        )

    @admin.display(description='Password', boolean=True)
    def is_password_protected_display(self, obj: Clipboard) -> bool:
        """Show boolean icon for password protection."""
        return obj.is_password_protected()

    # ── Summary Statistics in Change List ────────────────────────────────────

    def changelist_view(self, request, extra_context=None):
        """Add aggregate statistics to the change list view."""
        extra_context = extra_context or {}
        now = timezone.now()

        total = Clipboard.objects.count()
        active = Clipboard.objects.filter(
            expires_at__gt=now
        ).count() + Clipboard.objects.filter(expires_at__isnull=True).count()
        expired = Clipboard.objects.filter(
            expires_at__isnull=False,
            expires_at__lt=now
        ).count()
        total_views = sum(
            c.views for c in Clipboard.objects.only('views')
        )

        extra_context['stats'] = {
            'total': total,
            'active': active,
            'expired': expired,
            'total_views': total_views,
        }

        return super().changelist_view(request, extra_context=extra_context)


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    """
    Admin dashboard view for User Feedback entries.
    """
    list_display = ['name', 'email', 'subject', 'created_at', 'ip_address']
    search_fields = ['name', 'email', 'subject', 'message', 'ip_address']
    list_filter = ['created_at']
    readonly_fields = ['name', 'email', 'subject', 'message', 'created_at', 'ip_address']

    fieldsets = [
        ('Feedback Details', {
            'fields': ['name', 'email', 'subject', 'message'],
        }),
        ('Metadata', {
            'fields': ['created_at', 'ip_address'],
        }),
    ]

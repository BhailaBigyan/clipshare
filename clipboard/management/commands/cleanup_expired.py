"""
clipboard/management/commands/cleanup_expired.py
=================================================
Management command to delete expired clipboards.

Usage:
    python manage.py cleanup_expired
    python manage.py cleanup_expired --dry-run

Can be scheduled via cron/Task Scheduler for automated cleanup.
Example cron (every hour):
    0 * * * * cd /app && python manage.py cleanup_expired >> /var/log/clipshare_cleanup.log 2>&1
"""

from django.core.management.base import BaseCommand
from clipboard.services import ClipboardService


class Command(BaseCommand):
    help = 'Delete all expired clipboard entries from the database.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Show how many clipboards would be deleted without actually deleting them.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']

        if dry_run:
            from clipboard.models import Clipboard
            from django.utils import timezone
            count = Clipboard.objects.filter(
                expires_at__isnull=False,
                expires_at__lt=timezone.now(),
            ).count()
            self.stdout.write(
                self.style.WARNING(f'[DRY RUN] Would delete {count} expired clipboard(s).')
            )
            return

        deleted = ClipboardService.cleanup_expired()
        self.stdout.write(
            self.style.SUCCESS(f'Successfully deleted {deleted} expired clipboard(s).')
        )

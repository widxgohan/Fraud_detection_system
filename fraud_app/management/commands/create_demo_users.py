"""
Management command to create demo users with different roles.
"""

from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from fraud_app.models import UserProfile


class Command(BaseCommand):
    help = 'Create demo users with different roles for testing'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Reset existing demo users',
        )

    def handle(self, *args, **options):
        reset = options.get('reset', False)

        if reset:
            # Delete existing demo users
            User.objects.filter(username__in=['admin_user', 'analyst_user']).delete()
            self.stdout.write(self.style.WARNING('Deleted existing demo users'))

        # Create admin user
        admin_user, created = User.objects.get_or_create(
            username='admin_user',
            defaults={
                'email': 'admin@fraudguard.com',
                'is_staff': True,
                'is_superuser': True,
            }
        )
        if created:
            admin_user.set_password('admin123')
            admin_user.save()
            self.stdout.write(self.style.SUCCESS('Created admin user: admin_user / admin123'))

        # Create or get admin profile
        admin_profile, _ = UserProfile.objects.get_or_create(user=admin_user)
        admin_profile.role = 'admin'
        admin_profile.save()

        # Create analyst user
        analyst_user, created = User.objects.get_or_create(
            username='analyst_user',
            defaults={
                'email': 'analyst@fraudguard.com',
            }
        )
        if created:
            analyst_user.set_password('analyst123')
            analyst_user.save()
            self.stdout.write(self.style.SUCCESS('Created analyst user: analyst_user / analyst123'))

        # Create or get analyst profile
        analyst_profile, _ = UserProfile.objects.get_or_create(user=analyst_user)
        analyst_profile.role = 'analyst'
        analyst_profile.save()

        self.stdout.write(self.style.SUCCESS('\nDemo users created successfully!'))
        self.stdout.write('=' * 50)
        self.stdout.write('Admin credentials:  admin_user / admin123')
        self.stdout.write('Analyst credentials: analyst_user / analyst123')
        self.stdout.write('=' * 50)
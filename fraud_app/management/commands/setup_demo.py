"""
Management command to setup demo data for fraud detection system.
Creates sample users, transactions, and user profiles.
"""

from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
import random
import uuid

from fraud_app.models import (
    UserProfile, Transaction, UserBehaviorProfile,
    FraudCase, Device, Country, Merchant
)


class Command(BaseCommand):
    help = 'Setup demo data for fraud detection system'

    def add_arguments(self, parser):
        parser.add_argument(
            '--transactions',
            type=int,
            default=50,
            help='Number of transactions to generate'
        )

    def handle(self, *args, **options):
        num_transactions = options['transactions']

        self.stdout.write('Setting up demo data...')

        # Create demo users
        self._create_users()

        # Create reference data
        self._create_reference_data()

        # Create user profiles
        self._create_user_profiles(20)

        # Create transactions
        self._create_transactions(num_transactions)

        # Create sample cases
        self._create_cases()

        self.stdout.write(self.style.SUCCESS('Demo data setup complete!'))
        self.stdout.write('')
        self.stdout.write('Login credentials:')
        self.stdout.write('  Admin: admin / admin123')
        self.stdout.write('  Analyst: analyst / analyst123')

    def _create_users(self):
        """Create demo users."""
        users_data = [
            ('admin', 'admin123', 'admin', 'Administrator'),
            ('analyst', 'analyst123', 'analyst', 'Fraud Analyst'),
            ('analyst2', 'analyst123', 'analyst', 'Fraud Analyst'),
        ]

        for username, password, role, display_name in users_data:
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_password(password)
                user.save()

                UserProfile.objects.create(
                    user=user,
                    role=role
                )
                self.stdout.write(f'Created user: {username} ({role})')

    def _create_reference_data(self):
        """Create reference data (devices, countries, merchants)."""
        devices = [
            {'name': 'mobile', 'risk_multiplier': 1.0},
            {'name': 'desktop', 'risk_multiplier': 0.9},
            {'name': 'tablet', 'risk_multiplier': 0.95},
            {'name': 'POS_terminal', 'risk_multiplier': 0.7},
            {'name': 'ATM', 'risk_multiplier': 0.8},
        ]
        for d in devices:
            Device.objects.get_or_create(name=d['name'], defaults=d)

        countries = [
            {'name': 'United States', 'code': 'USA', 'risk_score': 0.1},
            {'name': 'United Kingdom', 'code': 'GBR', 'risk_score': 0.1},
            {'name': 'Canada', 'code': 'CAN', 'risk_score': 0.1},
            {'name': 'Germany', 'code': 'DEU', 'risk_score': 0.1},
            {'name': 'Brazil', 'code': 'BRA', 'risk_score': 0.25},
            {'name': 'Russia', 'code': 'RUS', 'risk_score': 0.4},
            {'name': 'Nigeria', 'code': 'NGA', 'risk_score': 0.5},
        ]
        for c in countries:
            Country.objects.get_or_create(code=c['code'], defaults=c)

        merchants = [
            {'name': 'Amazon', 'category': 'online_shopping', 'country': 'USA', 'risk_score': 0.1},
            {'name': 'Walmart', 'category': 'retail', 'country': 'USA', 'risk_score': 0.1},
            {'name': 'Starbucks', 'category': 'restaurant', 'country': 'USA', 'risk_score': 0.1},
            {'name': 'Shell Station', 'category': 'retail', 'country': 'USA', 'risk_score': 0.15},
            {'name': 'Unknown Merchant', 'category': 'retail', 'country': 'NGA', 'risk_score': 0.6},
        ]
        for m in merchants:
            Merchant.objects.get_or_create(name=m['name'], defaults=m)

    def _create_user_profiles(self, count):
        """Create user behavior profiles."""
        countries = Country.objects.all()
        devices = Device.objects.all()

        for i in range(1, count + 1):
            user_id = f'USER_{i:05d}'
            country = random.choice(countries)

            UserBehaviorProfile.objects.get_or_create(
                user_id=user_id,
                defaults={
                    'avg_transaction_amount': random.uniform(50, 200),
                    'max_transaction_amount': random.uniform(500, 2000),
                    'transaction_count': random.randint(5, 100),
                    'usual_country': country.name,
                    'usual_country_code': country.code,
                    'usual_device_type': random.choice(devices).name,
                    'usual_transaction_hour': random.randint(8, 20),
                    'night_transaction_ratio': random.uniform(0, 0.3),
                    'foreign_transaction_ratio': random.uniform(0, 0.2),
                }
            )

    def _create_transactions(self, count):
        """Create sample transactions."""
        countries = Country.objects.all()
        devices = Device.objects.all()
        merchants = Merchant.objects.all()

        user_ids = [f'USER_{i:05d}' for i in range(1, 21)]
        statuses = ['pending', 'approved', 'rejected', 'investigating']
        risk_levels = ['LOW', 'MEDIUM', 'HIGH']

        for i in range(count):
            user_id = random.choice(user_ids)
            country = random.choice(countries)
            device = random.choice(devices)
            merchant = random.choice(merchants)

            # Determine if fraud (roughly 15%)
            is_fraud = random.random() < 0.15
            is_high_risk = is_fraud or random.random() < 0.1

            if is_high_risk:
                risk_level = 'HIGH'
                fraud_probability = random.uniform(70, 95)
            else:
                risk_level = random.choice(['LOW', 'MEDIUM', 'LOW', 'LOW'])
                fraud_probability = random.uniform(5, 60)

            amount = random.uniform(10, 2000) if is_fraud else random.uniform(10, 500)

            timestamp = timezone.now() - timedelta(
                hours=random.randint(0, 168),
                minutes=random.randint(0, 59)
            )

            Transaction.objects.create(
                transaction_id=f'TXN_{uuid.uuid4().hex[:12].upper()}',
                user_id=user_id,
                amount=amount,
                timestamp=timestamp,
                country=country.name,
                country_code=country.code,
                device_type=device.name,
                merchant=merchant.name,
                merchant_category=merchant.category,
                is_foreign=random.choice([True, False]),
                is_night=timestamp.hour >= 22 or timestamp.hour <= 6,
                distance_from_home=random.uniform(0, 500),
                is_fraud=is_fraud,
                fraud_probability=fraud_probability,
                risk_level=risk_level,
                prediction_model='ensemble',
                status=random.choice(statuses),
                ai_explanation={
                    'explanations': [
                        {'feature': 'amount', 'importance': 0.3, 'reason': 'High transaction amount'},
                        {'feature': 'location', 'importance': 0.2, 'reason': 'Foreign transaction'},
                    ]
                }
            )

        self.stdout.write(f'Created {count} transactions')

    def _create_cases(self):
        """Create sample fraud cases."""
        transactions = Transaction.objects.filter(status='pending')[:5]

        case = FraudCase.objects.create(
            case_id='CASE_001',
            title='Suspicious Pattern Investigation',
            description='Multiple high-value transactions from unusual locations',
            status='open',
            priority='high',
            created_by=User.objects.filter(username='admin').first(),
        )

        for tx in transactions:
            case.transactions.add(tx)

        self.stdout.write('Created sample cases')
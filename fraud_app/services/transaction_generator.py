"""
Transaction Generator Service - Real-time transaction simulation.

Features:
- Generate realistic transactions continuously
- Configurable speed (transactions per second)
- Inject fraud anomalies
- Store in database
- Auto-predict with ML model
"""

import os
import json
import random
import uuid
import threading
import time
import numpy as np
from datetime import datetime, timedelta
from django.utils import timezone
from django.conf import settings
import hashlib
import logging

logger = logging.getLogger(__name__)
ALERT_RISK_THRESHOLD = 0.5


class TransactionGenerator:
    """
    Real-time transaction generator with anomaly injection.

    Generates realistic financial transactions with configurable:
    - Speed (transactions per second)
    - Fraud rate
    - Anomaly patterns
    """

    _instance = None
    _lock = threading.Lock()

    # Merchant categories with weights
    MERCHANT_CATEGORIES = {
        'retail': 0.25,
        'online_shopping': 0.20,
        'restaurant': 0.15,
        'groceries': 0.12,
        'travel': 0.08,
        'entertainment': 0.07,
        'utility': 0.05,
        'healthcare': 0.04,
        'education': 0.02,
        'financial': 0.02,
    }

    # Countries with risk scores
    COUNTRIES = [
        {'name': 'United States', 'code': 'USA', 'risk': 0.1},
        {'name': 'United Kingdom', 'code': 'GBR', 'risk': 0.1},
        {'name': 'Canada', 'code': 'CAN', 'risk': 0.1},
        {'name': 'Germany', 'code': 'DEU', 'risk': 0.1},
        {'name': 'France', 'code': 'FRA', 'risk': 0.1},
        {'name': 'Japan', 'code': 'JPN', 'risk': 0.1},
        {'name': 'Australia', 'code': 'AUS', 'risk': 0.15},
        {'name': 'Brazil', 'code': 'BRA', 'risk': 0.25},
        {'name': 'Russia', 'code': 'RUS', 'risk': 0.4},
        {'name': 'Nigeria', 'code': 'NGA', 'risk': 0.5},
        {'name': 'China', 'code': 'CHN', 'risk': 0.2},
        {'name': 'India', 'code': 'IND', 'risk': 0.2},
    ]

    # Device types
    DEVICES = [
        {'name': 'mobile', 'risk': 1.0},
        {'name': 'desktop', 'risk': 0.9},
        {'name': 'tablet', 'risk': 0.95},
        {'name': 'POS_terminal', 'risk': 0.7},
        {'name': 'ATM', 'risk': 0.8},
    ]

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, 'initialized'):
            self.running = False
            self.speed = 1  # transactions per second
            self.fraud_rate = 0.03  # 3% fraud rate
            self.thread = None
            self.transaction_count = 0
            self.fraud_count = 0
            self.ml_model = None
            self.user_profiles = {}
            self.base_time = timezone.now()
            self.initialized = True
            self._user_ids = self._generate_user_ids(1000)

    def _generate_user_ids(self, count):
        """Generate user IDs."""
        return [f"USER_{i:05d}" for i in range(1, count + 1)]

    def set_ml_model(self, model):
        """Set the ML model for predictions."""
        self.ml_model = model

    def set_speed(self, speed):
        """Set transaction generation speed (transactions per second)."""
        self.speed = max(0.1, min(10, speed))

    def set_fraud_rate(self, rate):
        """Set fraud rate (0.0 to 1.0)."""
        self.fraud_rate = max(0.0, min(1.0, rate))

    def start(self):
        """Start the transaction generator."""
        if self.running:
            return False, "Generator already running"

        self.running = True
        self.thread = threading.Thread(target=self._generate_loop, daemon=True)
        self.thread.start()
        return True, "Generator started"

    def stop(self):
        """Stop the transaction generator."""
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)
        return True, "Generator stopped"

    def _generate_loop(self):
        """Main generation loop."""
        while self.running:
            start_time = time.time()

            # Generate transaction
            self._generate_transaction()

            # Calculate sleep time to maintain speed
            if self.speed > 0:
                elapsed = time.time() - start_time
                sleep_time = max(0, (1.0 / self.speed) - elapsed)
                time.sleep(sleep_time)

    def _generate_transaction(self):
        """Generate a single transaction."""
        try:
            # Determine if this should be fraud
            is_fraud = random.random() < self.fraud_rate

            # Generate user ID
            user_id = random.choice(self._user_ids)

            # Get or create user profile
            profile = self.user_profiles.get(user_id)
            if profile is None:
                profile = self._generate_user_profile(user_id)
                self.user_profiles[user_id] = profile

            # Generate transaction based on profile
            transaction = self._create_transaction(user_id, profile, is_fraud)

            # Save transaction and predict
            self._save_and_predict(transaction)

            self.transaction_count += 1
            if is_fraud:
                self.fraud_count += 1

        except Exception as e:
            logger.error(f"Error generating transaction: {e}")

    def _generate_user_profile(self, user_id):
        """Generate a user behavior profile."""
        # Pick a "usual" country (favor low-risk countries)
        usual_country = random.choices(
            [c for c in self.COUNTRIES if c['risk'] < 0.3],
            weights=[c['risk'] for c in self.COUNTRIES if c['risk'] < 0.3]
        )[0]

        return {
            'user_id': user_id,
            'avg_amount': max(50, np.random.exponential(100)),
            'max_amount': max(500, np.random.exponential(500)),
            'usual_country': usual_country['name'],
            'usual_country_code': usual_country['code'],
            'usual_device': random.choice(['mobile', 'desktop']),
            'usual_hour': int(np.random.normal(12, 4)) % 24,
            'night_ratio': random.random() * 0.3,
            'foreign_ratio': random.random() * 0.2,
        }

    def _create_transaction(self, user_id, profile, is_fraud):
        """Create a transaction dictionary."""
        # Generate base transaction
        tx_time = timezone.now() + timedelta(seconds=random.randint(-3600, 3600))
        hour = tx_time.hour

        # Amount with skewed distribution
        if is_fraud:
            # Fraud: often higher amounts
            amount = random.choice([
                random.uniform(500, 2000),  # High amount fraud
                random.uniform(200, 500),   # Medium amount fraud
                random.uniform(50, 200),    # Low amount but anomalous
            ])
        else:
            # Normal: mostly small, some large
            amount = np.random.exponential(100)
            amount = max(5, min(amount, 1000))

        # Determine country
        if is_fraud:
            # Fraud: higher chance of unusual country
            if random.random() < 0.6:
                # Pick high-risk country
                country = random.choice([c for c in self.COUNTRIES if c['risk'] >= 0.3])
            else:
                # Pick user's usual country
                country = next((c for c in self.COUNTRIES if c['code'] == profile['usual_country_code']),
                              self.COUNTRIES[0])
        else:
            # Normal: mostly use profile's usual country
            if random.random() < profile['foreign_ratio']:
                country = random.choice(self.COUNTRIES)
            else:
                country = next((c for c in self.COUNTRIES if c['code'] == profile['usual_country_code']),
                              self.COUNTRIES[0])

        # Determine device
        if is_fraud:
            device = random.choice(self.DEVICES)
        else:
            device = {'name': profile['usual_device'], 'risk': 1.0}

        # Determine merchant
        merchant_category = random.choices(
            list(self.MERCHANT_CATEGORIES.keys()),
            weights=list(self.MERCHANT_CATEGORIES.values())
        )[0]

        merchants_by_category = {
            'retail': ['Walmart', 'Target', 'Costco', 'Best Buy'],
            'online_shopping': ['Amazon', 'eBay', 'Shopify Stores'],
            'restaurant': ['McDonalds', 'Starbucks', 'Chipotle'],
            'groceries': ['Whole Foods', 'Trader Joes', 'Kroger'],
            'travel': ['Delta Airlines', 'Marriott', 'Airbnb'],
            'entertainment': ['Netflix', 'Spotify', 'AMC Theaters'],
            'utility': ['Electric Company', 'Water Utility', 'Gas Company'],
            'healthcare': ['CVS Pharmacy', 'Walgreens', 'Medical Center'],
            'education': ['University', 'Online Course', 'Training Institute'],
            'financial': ['Bank Transfer', 'Investment Firm'],
        }
        merchant = random.choice(merchants_by_category.get(merchant_category, ['Generic Merchant']))

        # Determine if night transaction
        is_night = 6 <= hour <= 6  # 10pm to 6am

        # Determine if foreign
        is_foreign = country['code'] != profile['usual_country_code']

        # Build transaction dict (matching expected ML features)
        transaction = {
            'transaction_id': f"TXN_{uuid.uuid4().hex[:12].upper()}",
            'user_id': user_id,
            'amount': round(amount, 2),
            'timestamp': tx_time.isoformat(),
            'country': country['name'],
            'country_code': country['code'],
            'device_type': device['name'],
            'merchant': merchant,
            'merchant_category': merchant_category,
            'is_foreign': is_foreign,
            'is_night': is_night,
            'distance_from_home': round(random.uniform(0, 500), 2) if is_fraud else round(random.uniform(0, 100), 2),
            'is_fraud': is_fraud,  # Hidden ground truth
            'hour': hour,
            'day_of_week': tx_time.weekday(),
        }

        return transaction

    def _save_and_predict(self, transaction):
        """Save transaction to DB and run ML prediction."""
        try:
            from fraud_app.models import Alert, Transaction, UserBehaviorProfile, Prediction

            # Compute baseline risk before save (used if model unavailable).
            risk_score = self._compute_fallback_risk_score(transaction)
            risk_level = self._risk_level_from_score(risk_score)

            # Save to database
            tx = Transaction.objects.create(
                transaction_id=transaction['transaction_id'],
                user_id=transaction['user_id'],
                amount=transaction['amount'],
                timestamp=transaction['timestamp'],
                country=transaction['country'],
                country_code=transaction['country_code'],
                device_type=transaction['device_type'],
                merchant=transaction['merchant'],
                merchant_category=transaction['merchant_category'],
                is_foreign=transaction['is_foreign'],
                is_night=transaction['is_night'],
                distance_from_home=transaction['distance_from_home'],
                is_fraud=transaction['is_fraud'],  # Hidden ground truth
                risk_score=risk_score,
                fraud_probability=round(risk_score * 100, 2),
                risk_level=risk_level,
                status='pending' if risk_score >= ALERT_RISK_THRESHOLD else 'approved',
                source='live',
            )

            # Run prediction if model is available
            if self.ml_model and self.ml_model.is_fitted:
                # Map transaction to ML features
                ml_features = self._map_to_ml_features(transaction)
                result = self.ml_model.predict(ml_features)

                if 'error' not in result:
                    model_score = float(result.get('probability', risk_score))
                    model_level = result.get('risk_level', self._risk_level_from_score(model_score))

                    # Update transaction with prediction
                    tx.risk_score = model_score
                    tx.fraud_probability = round(model_score * 100, 2)
                    tx.risk_level = model_level
                    tx.prediction_model = 'ensemble'
                    tx.ai_explanation = result.get('explanation', {})
                    tx.status = 'pending' if model_score >= ALERT_RISK_THRESHOLD else 'approved'
                    tx.save()

                    # Save prediction record
                    Prediction.objects.create(
                        transaction=tx,
                        input_data=ml_features,
                        prediction='fraud' if result['prediction'] == 1 else 'legitimate',
                        fraud_probability=round(model_score * 100, 2),
                        risk_level=model_level,
                        model_used='ensemble',
                    )

            if tx.risk_level == 'HIGH':
                Alert.objects.get_or_create(
                    transaction=tx,
                    defaults={
                        'message': f"Fraud detected: {tx.transaction_id} (${tx.amount})",
                        'risk_score': tx.risk_score,
                        'risk_level': tx.risk_level,
                    },
                )

            # Update user behavior profile
            self._update_user_profile(transaction)

        except Exception as e:
            logger.error(f"Error saving transaction: {e}")

    def _risk_level_from_score(self, score):
        """Map risk score (0-1) to LOW/MEDIUM/HIGH."""
        if score > 0.8:
            return 'HIGH'
        if score > 0.5:
            return 'MEDIUM'
        return 'LOW'

    def _compute_fallback_risk_score(self, transaction):
        """Compute placeholder risk score when ML model is unavailable."""
        country_risk = next(
            (c['risk'] for c in self.COUNTRIES if c['code'] == transaction['country_code']),
            0.1
        )
        amount_factor = min(float(transaction['amount']) / 2000.0, 1.0)
        distance_factor = min(float(transaction['distance_from_home']) / 500.0, 1.0)

        score = (
            0.35 * country_risk +
            0.30 * amount_factor +
            0.15 * (1.0 if transaction['is_foreign'] else 0.0) +
            0.10 * (1.0 if transaction['is_night'] else 0.0) +
            0.10 * distance_factor
        )
        return max(0.0, min(1.0, float(score)))

    def _map_to_ml_features(self, transaction):
        """Map transaction to ML model features."""
        # Map to the features expected by the ML model
        # This depends on the training data features
        return {
            'amount': transaction['amount'],
            'time': transaction['hour'],
            'day_of_week': transaction['day_of_week'],
            'transaction_type': transaction['merchant_category'],
            'merchant_category': transaction['merchant_category'],
            'location_risk': 'high' if transaction['country_code'] in ['RUS', 'NGA'] else 'low',
            'device_type': transaction['device_type'],
            'account_age_days': random.randint(30, 1000),
            'transaction_frequency': random.randint(1, 20),
            'avg_transaction_amount': transaction['amount'] * 0.9,  # Approximate
            'distance_from_home': transaction['distance_from_home'],
            'is_foreign_transaction': 1 if transaction['is_foreign'] else 0,
            'is_night_transaction': 1 if transaction['is_night'] else 0,
        }

    def _update_user_profile(self, transaction):
        """Update user behavior profile."""
        try:
            from fraud_app.models import UserBehaviorProfile

            profile, _ = UserBehaviorProfile.objects.get_or_create(
                user_id=transaction['user_id']
            )

            # Update profile stats
            profile.transaction_count += 1

            # Update average amount (running average)
            if profile.transaction_count == 1:
                profile.avg_transaction_amount = transaction['amount']
            else:
                profile.avg_transaction_amount = (
                    (profile.avg_transaction_amount * (profile.transaction_count - 1) + transaction['amount'])
                    / profile.transaction_count
                )

            # Update max amount
            if transaction['amount'] > profile.max_transaction_amount:
                profile.max_transaction_amount = transaction['amount']

            # Update usual country
            if profile.transaction_count <= 5:
                profile.usual_country = transaction['country']
                profile.usual_country_code = transaction['country_code']

            # Update usual device
            if profile.transaction_count <= 3:
                profile.usual_device_type = transaction['device_type']

            # Update fraud count
            if transaction['is_fraud']:
                profile.fraud_count += 1

            # Update night/foreign ratios
            if transaction['is_night']:
                profile.night_transaction_ratio = (
                    profile.night_transaction_ratio * (profile.transaction_count - 1) + 1
                ) / profile.transaction_count
            else:
                profile.night_transaction_ratio = (
                    profile.night_transaction_ratio * (profile.transaction_count - 1)
                ) / profile.transaction_count

            if transaction['is_foreign']:
                profile.foreign_transaction_ratio = (
                    profile.foreign_transaction_ratio * (profile.transaction_count - 1) + 1
                ) / profile.transaction_count
            else:
                profile.foreign_transaction_ratio = (
                    profile.foreign_transaction_ratio * (profile.transaction_count - 1)
                ) / profile.transaction_count

            profile.last_transaction_at = transaction['timestamp']
            profile.save()

        except Exception as e:
            logger.error(f"Error updating user profile: {e}")

    def get_status(self):
        """Get generator status."""
        return {
            'running': self.running,
            'speed': self.speed,
            'fraud_rate': self.fraud_rate,
            'total_transactions': self.transaction_count,
            'fraud_transactions': self.fraud_count,
        }


# Global instance
_generator = None


def get_generator():
    """Get global generator instance."""
    global _generator
    if _generator is None:
        _generator = TransactionGenerator()
    return _generator

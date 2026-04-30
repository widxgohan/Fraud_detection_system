import random
import time
import uuid
from decimal import Decimal

from django.utils import timezone

from fraud_app.models import Alert, Transaction


HIGH_RISK_THRESHOLD = 0.8
MEDIUM_RISK_THRESHOLD = 0.5

COUNTRIES = [
    ("United States", "USA"),
    ("United Kingdom", "GBR"),
    ("Canada", "CAN"),
    ("France", "FRA"),
    ("Germany", "DEU"),
    ("Brazil", "BRA"),
    ("Nigeria", "NGA"),
    ("Russia", "RUS"),
]

MERCHANTS = [
    ("Amazon", "online_shopping"),
    ("Walmart", "retail"),
    ("Delta Airlines", "travel"),
    ("Starbucks", "restaurant"),
    ("Bank Transfer", "financial"),
    ("Kroger", "groceries"),
    ("Netflix", "entertainment"),
]

DEVICES = ["mobile", "desktop", "tablet", "ATM", "POS_terminal"]


def risk_level_from_score(score):
    if score > HIGH_RISK_THRESHOLD:
        return "HIGH"
    if score > MEDIUM_RISK_THRESHOLD:
        return "MEDIUM"
    return "LOW"


def create_alert_for_transaction(transaction):
    if transaction.risk_level != "HIGH":
        return None

    alert, _ = Alert.objects.get_or_create(
        transaction=transaction,
        defaults={
            "message": f"Fraud detected: {transaction.transaction_id} (${transaction.amount})",
            "risk_score": transaction.risk_score,
            "risk_level": transaction.risk_level,
        },
    )
    return alert


def notify_fraud(transaction):
    """Persist fraud notification data without interrupting the stream."""
    return create_alert_for_transaction(transaction)


def generate_live_transaction():
    """Create one live transaction and an alert when risk is HIGH."""
    is_high_risk_seed = random.random() < 0.18
    risk_score = round(
        random.uniform(0.81, 0.98) if is_high_risk_seed else random.uniform(0.05, 0.79),
        3,
    )
    risk_level = risk_level_from_score(risk_score)
    country_name, country_code = random.choice(COUNTRIES)
    merchant, merchant_category = random.choice(MERCHANTS)
    amount = Decimal(str(round(random.uniform(250, 1800), 2))) if risk_level == "HIGH" else Decimal(str(round(random.uniform(5, 240), 2)))
    timestamp = timezone.now()

    transaction = Transaction.objects.create(
        transaction_id=f"TXN_{int(time.time())}_{uuid.uuid4().hex[:8].upper()}",
        user_id=f"USER_{random.randint(1, 99999):05d}",
        amount=amount,
        risk_score=risk_score,
        fraud_probability=round(risk_score * 100, 2),
        risk_level=risk_level,
        status="pending",
        source="live",
        timestamp=timestamp,
        country=country_name,
        country_code=country_code,
        device_type=random.choice(DEVICES),
        merchant=merchant,
        merchant_category=merchant_category,
        is_foreign=country_code not in {"USA", "CAN", "GBR"},
        is_night=timestamp.hour >= 22 or timestamp.hour < 6,
        distance_from_home=round(random.uniform(0, 500), 2),
        is_fraud=risk_level == "HIGH",
        prediction_model="live-rule-engine",
        ai_explanation={
            "source": "live_monitor",
            "rule": "risk_score > 0.8 creates a fraud alert",
        },
    )

    create_alert_for_transaction(transaction)
    return transaction


def serialize_transaction(transaction):
    return {
        "id": transaction.id,
        "transaction_id": transaction.transaction_id,
        "user": transaction.user_id,
        "amount": float(transaction.amount),
        "risk_score": round(float(transaction.risk_score or 0), 3),
        "risk_level": transaction.risk_level,
        "status": transaction.status,
        "timestamp": transaction.timestamp.isoformat(),
    }

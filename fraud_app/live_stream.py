import logging
import threading
import time
from datetime import timedelta

from django.db import close_old_connections
from django.utils import timezone

from fraud_app.models import Transaction
from fraud_app.services.live_monitor import (
    generate_live_transaction,
    notify_fraud,
    serialize_transaction,
)


logger = logging.getLogger(__name__)

is_streaming = False
_stream_lock = threading.Lock()
_stream_thread = None
_recent_fraud_window_seconds = 5


def start_stream():
    global is_streaming
    with _stream_lock:
        is_streaming = True
    ensure_stream_thread()
    return get_stream_status()


def stop_stream():
    global is_streaming
    with _stream_lock:
        is_streaming = False
    return get_stream_status()


def get_latest_transaction_id():
    return (
        Transaction.objects.order_by("-id")
        .values_list("id", flat=True)
        .first()
        or 0
    )


def get_stream_status():
    with _stream_lock:
        running = is_streaming
    return {
        "status": "running" if running else "stopped",
        "is_streaming": running,
        "thread_alive": bool(_stream_thread and _stream_thread.is_alive()),
    }


def should_stream():
    with _stream_lock:
        return is_streaming


def ensure_stream_thread():
    global _stream_thread
    if _stream_thread and _stream_thread.is_alive():
        return

    _stream_thread = threading.Thread(target=stream_loop, daemon=True)
    _stream_thread.start()


def stream_loop():
    while True:
        close_old_connections()
        if should_stream():
            generate_once_if_running()
        time.sleep(2)


def generate_once_if_running():
    if not should_stream():
        return None

    try:
        tx = generate_live_transaction()
        if tx.is_fraud:
            notify_fraud(tx)
        return tx
    except Exception:
        logger.exception("Live stream transaction generation failed")
        return None


def _empty_live_data(is_running=False):
    return {
        "stream": {
            **get_stream_status(),
            "user_is_running": is_running,
        },
        "stats": {
            "total": 0,
            "fraud": 0,
            "legit": 0,
            "pending": 0,
        },
        "recent_transactions": [],
        "transactions": [],
        "new_frauds": [],
    }


def get_live_data(start_id=None, stop_id=None, is_running=False):
    if start_id is None:
        return _empty_live_data(is_running=is_running)

    transactions = Transaction.objects.filter(
        id__gt=start_id,
        prediction_model="live-rule-engine",
        source="live",
        status="pending",
    )
    if stop_id is not None:
        transactions = transactions.filter(id__lte=stop_id)
    recent_transactions = list(transactions.order_by("-id")[:20])
    fraud_window_start = timezone.now() - timedelta(seconds=_recent_fraud_window_seconds)
    new_fraud_transactions = transactions.filter(
        is_fraud=True,
        timestamp__gte=fraud_window_start,
    ).order_by("-id")[:20]
    serialized_transactions = [serialize_transaction(t) for t in recent_transactions]

    return {
        "stream": {
            **get_stream_status(),
            "user_is_running": is_running,
        },
        "stats": {
            "total": transactions.count(),
            "fraud": transactions.filter(is_fraud=True).count(),
            "legit": transactions.filter(is_fraud=False).count(),
            "pending": transactions.filter(status="pending").count(),
        },
        "recent_transactions": serialized_transactions,
        "transactions": serialized_transactions,
        "new_frauds": [serialize_transaction(t) for t in new_fraud_transactions],
    }

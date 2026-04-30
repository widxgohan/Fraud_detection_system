import time
import logging

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from fraud_app.services.live_monitor import generate_live_transaction, notify_fraud
from fraud_app.live_stream import should_stream


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Generate one live transaction every 2 seconds for analyst monitoring."

    def add_arguments(self, parser):
        parser.add_argument(
            "--interval",
            type=float,
            default=2.0,
            help="Seconds to wait between generated transactions.",
        )

    def handle(self, *args, **options):
        interval = max(0.5, float(options["interval"]))
        self.stdout.write(self.style.SUCCESS(
            f"Live transaction generator started; interval={interval}s. Press Ctrl+C to stop."
        ))

        try:
            while True:
                close_old_connections()
                if should_stream():
                    try:
                        transaction = generate_live_transaction()
                        if transaction.is_fraud:
                            notify_fraud(transaction)
                        self.stdout.write(
                            f"{transaction.transaction_id} "
                            f"user={transaction.user_id} "
                            f"amount=${transaction.amount} "
                            f"risk={transaction.risk_score:.3f} "
                            f"level={transaction.risk_level}"
                        )
                    except Exception:
                        logger.exception("Live transaction generation failed")
                time.sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING("Live transaction generator stopped."))

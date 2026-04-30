"""
Management command to generate sample fraud data.
"""

from django.core.management.base import BaseCommand
from fraud_app.ml.pipeline import get_pipeline


class Command(BaseCommand):
    help = 'Generate sample fraud detection data'

    def handle(self, *args, **options):
        pipeline = get_pipeline()
        success, message = pipeline.load_and_preprocess(use_sample=True)

        if success:
            stats = pipeline.get_dataset_statistics()
            self.stdout.write(self.style.SUCCESS(f'Sample data generated successfully!'))
            self.stdout.write(f"Total transactions: {stats['total_transactions']}")
            self.stdout.write(f"Total frauds: {stats['total_frauds']}")
            self.stdout.write(f"Fraud percentage: {stats['fraud_percentage']}%")
        else:
            self.stdout.write(self.style.ERROR(f'Error: {message}'))

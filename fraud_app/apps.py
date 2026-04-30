# from django.apps import AppConfig


# class FraudAppConfig(AppConfig):
#     default_auto_field = 'django.db.models.BigAutoField'
#     name = 'fraud_app'

#     def ready(self):
#         from .live_stream import ensure_stream_thread

#         ensure_stream_thread()

from django.apps import AppConfig

class FraudAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'fraud_app'

    def ready(self):
        from django.db import connection
        try:
            with connection.cursor() as cursor:
                cursor.execute('PRAGMA journal_mode=WAL;')
        except Exception:
            pass
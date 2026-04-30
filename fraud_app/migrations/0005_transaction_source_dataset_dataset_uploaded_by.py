from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('fraud_app', '0004_alert'),
    ]

    operations = [
        migrations.AddField(
            model_name='dataset',
            name='uploaded_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='datasets', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='transaction',
            name='source',
            field=models.CharField(choices=[('admin_upload', 'Admin upload'), ('analyst_upload', 'Analyst upload'), ('live', 'Live')], db_index=True, default='admin_upload', max_length=20),
        ),
        migrations.AddField(
            model_name='transaction',
            name='dataset',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='transactions', to='fraud_app.dataset'),
        ),
    ]

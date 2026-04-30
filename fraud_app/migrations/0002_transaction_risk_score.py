from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('fraud_app', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='transaction',
            name='risk_score',
            field=models.FloatField(default=0.0),
        ),
    ]

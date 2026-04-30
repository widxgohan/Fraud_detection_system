# """
# Django Models for Fraud Detection Application.

# Complete models for fraud detection system including:
# - Users and authentication
# - Transactions
# - User behavior profiles
# - Fraud cases
# - Action logging/audit trail
# """

# from django.db import models
# from django.utils import timezone
# from django.contrib.auth.models import User


# class UserProfile(models.Model):
#     """Extended user profile for authentication and roles."""
#     ROLE_CHOICES = [
#         ('admin', 'Administrator'),
#         ('analyst', 'Fraud Analyst'),
#     ]

#     user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
#     role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='analyst')
#     created_at = models.DateTimeField(default=timezone.now)
#     last_login = models.DateTimeField(null=True, blank=True)

#     def __str__(self):
#         return f"{self.user.username} - {self.role}"


# class Merchant(models.Model):
#     """Merchant information."""
#     name = models.CharField(max_length=255, unique=True)
#     category = models.CharField(max_length=100)
#     country = models.CharField(max_length=100)
#     risk_score = models.FloatField(default=0.0)

#     def __str__(self):
#         return self.name


# class Device(models.Model):
#     """Device types for transactions."""
#     name = models.CharField(max_length=50, unique=True)
#     risk_multiplier = models.FloatField(default=1.0)

#     def __str__(self):
#         return self.name


# class Country(models.Model):
#     """Country information with risk scoring."""
#     name = models.CharField(max_length=100, unique=True)
#     code = models.CharField(max_length=3, unique=True)
#     risk_score = models.FloatField(default=0.0)

#     def __str__(self):
#         return self.name


# class UserBehaviorProfile(models.Model):
#     """User behavior profile for anomaly detection."""
#     user_id = models.CharField(max_length=50, unique=True, db_index=True)
#     avg_transaction_amount = models.FloatField(default=0.0)
#     max_transaction_amount = models.FloatField(default=0.0)
#     transaction_count = models.IntegerField(default=0)
#     usual_country = models.CharField(max_length=100, blank=True)
#     usual_country_code = models.CharField(max_length=3, blank=True)
#     usual_merchant_category = models.CharField(max_length=100, blank=True)
#     usual_device_type = models.CharField(max_length=50, blank=True)
#     usual_transaction_hour = models.IntegerField(default=12)  # 0-23
#     night_transaction_ratio = models.FloatField(default=0.0)
#     foreign_transaction_ratio = models.FloatField(default=0.0)
#     fraud_count = models.IntegerField(default=0)
#     last_transaction_at = models.DateTimeField(null=True, blank=True)
#     profile_updated_at = models.DateTimeField(auto_now=True)

#     def __str__(self):
#         return f"Profile for user {self.user_id}"


# class Transaction(models.Model):
#     """Main transaction model for fraud detection."""
#     RISK_LEVELS = [
#         ('LOW', 'Low Risk'),
#         ('MEDIUM', 'Medium Risk'),
#         ('HIGH', 'High Risk'),
#     ]

#     STATUS_CHOICES = [
#         ('pending', 'Pending'),
#         ('fraud', 'Fraud'),
#         ('legit', 'Legit'),
#     ]

#     transaction_id = models.CharField(max_length=50, unique=True, db_index=True)
#     user_id = models.CharField(max_length=50, db_index=True)
#     amount = models.DecimalField(max_digits=12, decimal_places=2)
#     timestamp = models.DateTimeField(default=timezone.now, db_index=True)
#     country = models.CharField(max_length=100)
#     country_code = models.CharField(max_length=3)
#     device_type = models.CharField(max_length=50)
#     merchant = models.CharField(max_length=255)
#     merchant_category = models.CharField(max_length=100)
#     is_foreign = models.BooleanField(default=False)
#     is_night = models.BooleanField(default=False)
#     distance_from_home = models.FloatField(default=0.0)

#     # ML Prediction fields
#     is_fraud = models.BooleanField(null=True, blank=True, db_index=True)  # Ground truth (hidden)
#     risk_score = models.FloatField(default=0.0)
#     fraud_probability = models.FloatField(null=True, blank=True)
#     risk_level = models.CharField(max_length=10, choices=RISK_LEVELS, blank=True)
#     prediction_model = models.CharField(max_length=100, blank=True)
#     ai_explanation = models.JSONField(default=dict, blank=True)

#     # Status
#     status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
#     reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_transactions')
#     reviewed_at = models.DateTimeField(null=True, blank=True)

#     class Meta:
#         ordering = ['-timestamp']
#         indexes = [
#             models.Index(fields=['-timestamp', 'risk_level']),
#             models.Index(fields=['user_id', '-timestamp']),
#             models.Index(fields=['status', 'risk_level']),
#         ]

#     def save(self, *args, **kwargs):
#         amount_value = float(self.amount or 0)
#         if amount_value > 300:
#             score = 0.9
#         elif amount_value > 200:
#             score = 0.6
#         else:
#             score = 0.2

#         if score > 0.8:
#             level = "High"
#         elif score > 0.5:
#             level = "Medium"
#         else:
#             level = "Low"

#         self.risk_score = score
#         self.risk_level = level.upper()
#         if not self.fraud_probability:
#             self.fraud_probability = score * 100.0
#         super().save(*args, **kwargs)

#     def __str__(self):
#         return f"TXN {self.transaction_id} - ${self.amount} - {self.risk_level}"


# class FraudCase(models.Model):
#     """Case management for grouping related transactions."""
#     STATUS_CHOICES = [
#         ('open', 'Open'),
#         ('in_progress', 'In Progress'),
#         ('closed', 'Closed'),
#         ('escalated', 'Escalated'),
#     ]

#     PRIORITY_CHOICES = [
#         ('low', 'Low'),
#         ('medium', 'Medium'),
#         ('high', 'High'),
#         ('critical', 'Critical'),
#     ]

#     case_id = models.CharField(max_length=50, unique=True, db_index=True)
#     title = models.CharField(max_length=255)
#     description = models.TextField(blank=True)
#     status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='open', db_index=True)
#     priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium')
#     assigned_to = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_cases')
#     created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='created_cases')
#     created_at = models.DateTimeField(default=timezone.now)
#     updated_at = models.DateTimeField(auto_now=True)
#     closed_at = models.DateTimeField(null=True, blank=True)
#     notes = models.TextField(blank=True)

#     # Related transactions
#     transactions = models.ManyToManyField(Transaction, related_name='cases', blank=True)

#     class Meta:
#         ordering = ['-created_at']

#     def __str__(self):
#         return f"Case {self.case_id} - {self.status}"


# class ActionLog(models.Model):
#     """Audit trail for all actions in the system."""
#     ACTION_TYPES = [
#         ('login', 'User Login'),
#         ('logout', 'User Logout'),
#         ('view_transaction', 'View Transaction'),
#         ('approve_transaction', 'Approve Transaction'),
#         ('reject_transaction', 'Reject Transaction'),
#         ('investigate_transaction', 'Mark for Investigation'),
#         ('create_case', 'Create Case'),
#         ('update_case', 'Update Case'),
#         ('close_case', 'Close Case'),
#         ('assign_case', 'Assign Case'),
#         ('train_model', 'Train Model'),
#         ('update_settings', 'Update Settings'),
#     ]

#     id = models.BigAutoField(primary_key=True)
#     user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='actions')
#     action_type = models.CharField(max_length=30, choices=ACTION_TYPES, db_index=True)
#     description = models.TextField()
#     transaction = models.ForeignKey(Transaction, on_delete=models.SET_NULL, null=True, blank=True, related_name='action_logs')
#     fraud_case = models.ForeignKey(FraudCase, on_delete=models.SET_NULL, null=True, blank=True, related_name='action_logs')
#     ip_address = models.GenericIPAddressField(null=True, blank=True)
#     user_agent = models.TextField(blank=True)
#     created_at = models.DateTimeField(default=timezone.now, db_index=True)

#     class Meta:
#         ordering = ['-created_at']
#         verbose_name_plural = 'Action Logs'

#     def __str__(self):
#         return f"{self.action_type} by {self.user} at {self.created_at}"


# class Dataset(models.Model):
#     """Model for storing uploaded datasets."""
#     name = models.CharField(max_length=255)
#     file = models.FileField(upload_to='datasets/')
#     uploaded_at = models.DateTimeField(default=timezone.now)
#     row_count = models.IntegerField(default=0)
#     column_count = models.IntegerField(default=0)
#     dataset_hash = models.CharField(max_length=64, blank=True, null=True, db_index=True)

#     class Meta:
#         ordering = ['-uploaded_at']

#     def __str__(self):
#         return self.name


# class TrainedModel(models.Model):
#     """Model for storing trained model information."""
#     name = models.CharField(max_length=255)
#     model_file = models.FileField(upload_to='models/')
#     processor_file = models.FileField(upload_to='processors/', null=True, blank=True)
#     features_file = models.FileField(upload_to='features/', null=True, blank=True)
#     created_at = models.DateTimeField(default=timezone.now)
#     accuracy = models.FloatField(default=0.0)
#     precision = models.FloatField(default=0.0)
#     recall = models.FloatField(default=0.0)
#     f1_score = models.FloatField(default=0.0)
#     auc_score = models.FloatField(default=0.0)
#     pr_auc = models.FloatField(default=0.0)
#     is_active = models.BooleanField(default=False)
#     dataset_hash = models.CharField(max_length=64, blank=True, null=True)
#     model_type = models.CharField(max_length=50, default='ensemble')

#     class Meta:
#         ordering = ['-created_at']

#     def __str__(self):
#         return f"{self.name} - {self.created_at.strftime('%Y-%m-%d %H:%M')}"


# class Prediction(models.Model):
#     """Model for storing prediction history."""
#     transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='predictions', null=True, blank=True)
#     input_data = models.JSONField(default=dict, blank=True)
#     prediction = models.CharField(max_length=20, default='unknown')
#     fraud_probability = models.FloatField(default=0.0)
#     risk_level = models.CharField(max_length=10, default='LOW', blank=True)
#     model_used = models.CharField(max_length=100, default='ensemble', blank=True)
#     created_at = models.DateTimeField(default=timezone.now)

#     class Meta:
#         ordering = ['-created_at']

#     def __str__(self):
#         return f"Prediction {self.id} - {self.prediction}"


# class SystemLog(models.Model):
#     """System logs for monitoring and debugging."""
#     LEVEL_CHOICES = [
#         ('DEBUG', 'Debug'),
#         ('INFO', 'Info'),
#         ('WARNING', 'Warning'),
#         ('ERROR', 'Error'),
#         ('CRITICAL', 'Critical'),
#     ]

#     level = models.CharField(max_length=10, choices=LEVEL_CHOICES, db_index=True)
#     message = models.TextField()
#     module = models.CharField(max_length=100, blank=True)
#     created_at = models.DateTimeField(default=timezone.now, db_index=True)

#     class Meta:
#         ordering = ['-created_at']

#     def __str__(self):
#         return f"{self.level} - {self.message[:50]}"

"""
Django Models for Fraud Detection Application.
"""

from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User


class UserProfile(models.Model):
    """Extended user profile for authentication and roles."""
    ROLE_CHOICES = [
        ('admin', 'Administrator'),
        ('analyst', 'Fraud Analyst'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='analyst')
    created_at = models.DateTimeField(default=timezone.now)
    last_login = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} - {self.role}"


class Merchant(models.Model):
    """Merchant information."""
    name = models.CharField(max_length=255, unique=True)
    category = models.CharField(max_length=100)
    country = models.CharField(max_length=100)
    risk_score = models.FloatField(default=0.0)

    def __str__(self):
        return self.name


class Device(models.Model):
    """Device types for transactions."""
    name = models.CharField(max_length=50, unique=True)
    risk_multiplier = models.FloatField(default=1.0)

    def __str__(self):
        return self.name


class Country(models.Model):
    """Country information with risk scoring."""
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=3, unique=True)
    risk_score = models.FloatField(default=0.0)

    def __str__(self):
        return self.name


class UserBehaviorProfile(models.Model):
    """User behavior profile for anomaly detection."""
    user_id = models.CharField(max_length=50, unique=True, db_index=True)
    avg_transaction_amount = models.FloatField(default=0.0)
    max_transaction_amount = models.FloatField(default=0.0)
    transaction_count = models.IntegerField(default=0)
    usual_country = models.CharField(max_length=100, blank=True)
    usual_country_code = models.CharField(max_length=3, blank=True)
    usual_merchant_category = models.CharField(max_length=100, blank=True)
    usual_device_type = models.CharField(max_length=50, blank=True)
    usual_transaction_hour = models.IntegerField(default=12)
    night_transaction_ratio = models.FloatField(default=0.0)
    foreign_transaction_ratio = models.FloatField(default=0.0)
    fraud_count = models.IntegerField(default=0)
    last_transaction_at = models.DateTimeField(null=True, blank=True)
    profile_updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile for user {self.user_id}"


class Transaction(models.Model):
    """Main transaction model for fraud detection."""
    RISK_LEVELS = [
        ('LOW', 'Low Risk'),
        ('MEDIUM', 'Medium Risk'),
        ('HIGH', 'High Risk'),
    ]

    # ── Status choices aligned with the whole codebase ────────────────────────
    # The views use: 'pending', 'approved', 'rejected', 'investigating', 'reviewed'
    STATUS_CHOICES = [
        ('pending',       'Pending'),
        ('approved',      'Approved'),
        ('rejected',      'Rejected'),
        ('investigating', 'Investigating'),
        ('reviewed',      'Reviewed'),
    ]
    SOURCE_CHOICES = [
        ('admin_upload',   'Admin upload'),
        ('analyst_upload', 'Analyst upload'),
        ('live',           'Live'),
    ]

    transaction_id = models.CharField(max_length=50, unique=True, db_index=True)
    user_id = models.CharField(max_length=50, db_index=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)
    country = models.CharField(max_length=100)
    country_code = models.CharField(max_length=3)
    device_type = models.CharField(max_length=50)
    merchant = models.CharField(max_length=255)
    merchant_category = models.CharField(max_length=100)
    is_foreign = models.BooleanField(default=False)
    is_night = models.BooleanField(default=False)
    distance_from_home = models.FloatField(default=0.0)

    # ML Prediction fields
    is_fraud = models.BooleanField(null=True, blank=True, db_index=True)
    risk_score = models.FloatField(default=0.0)
    fraud_probability = models.FloatField(null=True, blank=True)
    risk_level = models.CharField(max_length=10, choices=RISK_LEVELS, blank=True)
    prediction_model = models.CharField(max_length=100, blank=True)
    ai_explanation = models.JSONField(default=dict, blank=True)

    # Status & review
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', db_index=True)
    source = models.CharField(
        max_length=20,
        choices=SOURCE_CHOICES,
        default='admin_upload',
        db_index=True,
    )
    dataset = models.ForeignKey(
        'Dataset', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='transactions'
    )
    reviewed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='reviewed_transactions'
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-timestamp']
        indexes = [
            models.Index(fields=['-timestamp', 'risk_level']),
            models.Index(fields=['user_id', '-timestamp']),
            models.Index(fields=['status', 'risk_level']),
        ]

    def save(self, *args, **kwargs):
        # Keep explicit model/importer scores; otherwise fall back to a simple
        # amount-based rule for manually created transactions.
        amount_value = float(self.amount or 0)
        if self.risk_score:
            score = max(0.0, min(1.0, float(self.risk_score)))
        elif self.fraud_probability is not None:
            score = max(0.0, min(1.0, float(self.fraud_probability) / 100.0))
        elif amount_value > 300:
            score = 0.9
        elif amount_value > 200:
            score = 0.6
        else:
            score = 0.2

        if score > 0.8:
            level = "HIGH"
        elif score > 0.5:
            level = "MEDIUM"
        else:
            level = "LOW"

        self.risk_score = score
        self.risk_level = level
        if not self.fraud_probability:
            self.fraud_probability = score * 100.0
        super().save(*args, **kwargs)

    def __str__(self):
        return f"TXN {self.transaction_id} - ${self.amount} - {self.risk_level}"


class Alert(models.Model):
    """Real-time alert generated when a transaction crosses the fraud threshold."""
    transaction = models.OneToOneField(
        Transaction, on_delete=models.CASCADE, related_name='alert'
    )
    message = models.CharField(max_length=255)
    risk_score = models.FloatField(default=0.0)
    risk_level = models.CharField(max_length=10, choices=Transaction.RISK_LEVELS, default='HIGH')
    status = models.CharField(max_length=20, default='new', db_index=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['-created_at', 'risk_level']),
            models.Index(fields=['status', 'risk_level']),
        ]

    def __str__(self):
        return f"Alert {self.transaction.transaction_id} - {self.risk_level}"


class FraudCase(models.Model):
    """Case management for grouping related transactions."""
    STATUS_CHOICES = [
        ('open', 'Open'),
        ('in_progress', 'In Progress'),
        ('closed', 'Closed'),
        ('escalated', 'Escalated'),
    ]

    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ]

    case_id = models.CharField(max_length=50, unique=True, db_index=True)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='open', db_index=True)
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='medium')
    assigned_to = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='assigned_cases'
    )
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='created_cases'
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    transactions = models.ManyToManyField(Transaction, related_name='cases', blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Case {self.case_id} - {self.status}"


class ActionLog(models.Model):
    """Audit trail for all actions in the system."""
    ACTION_TYPES = [
        ('login', 'User Login'),
        ('logout', 'User Logout'),
        ('view_transaction', 'View Transaction'),
        ('approve_transaction', 'Approve Transaction'),
        ('reject_transaction', 'Reject Transaction'),
        ('investigate_transaction', 'Mark for Investigation'),
        ('create_case', 'Create Case'),
        ('update_case', 'Update Case'),
        ('close_case', 'Close Case'),
        ('assign_case', 'Assign Case'),
        ('train_model', 'Train Model'),
        ('update_settings', 'Update Settings'),
    ]

    id = models.BigAutoField(primary_key=True)
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='actions'
    )
    action_type = models.CharField(max_length=30, choices=ACTION_TYPES, db_index=True)
    description = models.TextField()
    transaction = models.ForeignKey(
        Transaction, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='action_logs'
    )
    fraud_case = models.ForeignKey(
        FraudCase, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='action_logs'
    )
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Action Logs'

    def __str__(self):
        return f"{self.action_type} by {self.user} at {self.created_at}"


class Dataset(models.Model):
    """Model for storing uploaded datasets."""
    name = models.CharField(max_length=255)
    file = models.FileField(upload_to='datasets/')
    uploaded_at = models.DateTimeField(default=timezone.now)
    row_count = models.IntegerField(default=0)
    column_count = models.IntegerField(default=0)
    dataset_hash = models.CharField(max_length=64, blank=True, null=True, db_index=True)
    uploaded_by = models.ForeignKey(
        'auth.User',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='datasets',
    )

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return self.name


class TrainedModel(models.Model):
    """Model for storing trained model information."""
    name = models.CharField(max_length=255)
    model_file = models.FileField(upload_to='models/')
    processor_file = models.FileField(upload_to='processors/', null=True, blank=True)
    features_file = models.FileField(upload_to='features/', null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    accuracy = models.FloatField(default=0.0)
    precision = models.FloatField(default=0.0)
    recall = models.FloatField(default=0.0)
    f1_score = models.FloatField(default=0.0)
    auc_score = models.FloatField(default=0.0)
    pr_auc = models.FloatField(default=0.0)
    is_active = models.BooleanField(default=False)
    dataset_hash = models.CharField(max_length=64, blank=True, null=True)
    model_type = models.CharField(max_length=50, default='ensemble')

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.name} - {self.created_at.strftime('%Y-%m-%d %H:%M')}"


class Prediction(models.Model):
    """Model for storing prediction history."""
    transaction = models.ForeignKey(
        Transaction, on_delete=models.CASCADE,
        related_name='predictions', null=True, blank=True
    )
    input_data = models.JSONField(default=dict, blank=True)
    prediction = models.CharField(max_length=20, default='unknown')
    fraud_probability = models.FloatField(default=0.0)
    risk_level = models.CharField(max_length=10, default='LOW', blank=True)
    model_used = models.CharField(max_length=100, default='ensemble', blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Prediction {self.id} - {self.prediction}"


class SystemLog(models.Model):
    """System logs for monitoring and debugging."""
    LEVEL_CHOICES = [
        ('DEBUG', 'Debug'),
        ('INFO', 'Info'),
        ('WARNING', 'Warning'),
        ('ERROR', 'Error'),
        ('CRITICAL', 'Critical'),
    ]

    level = models.CharField(max_length=10, choices=LEVEL_CHOICES, db_index=True)
    message = models.TextField()
    module = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.level} - {self.message[:50]}"

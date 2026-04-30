"""
Django Admin Configuration for Fraud Detection App.
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User
from .models import (
    UserProfile, Transaction, UserBehaviorProfile, FraudCase,
    ActionLog, Dataset, TrainedModel, Prediction, SystemLog,
    Merchant, Device, Country, Alert
)


# Inline admin for UserProfile
@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ['user', 'role', 'created_at', 'last_login']
    list_filter = ['role']
    search_fields = ['user__username', 'user__email']


# Inline for extending User admin
class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    verbose_name_plural = 'Profile'


# Extend User admin
class UserAdmin(BaseUserAdmin):
    inlines = (UserProfileInline,)


# Re-register User
admin.site.unregister(User)
admin.site.register(User, UserAdmin)


@admin.register(Merchant)
class MerchantAdmin(admin.ModelAdmin):
    list_display = ['name', 'category', 'country', 'risk_score']
    search_fields = ['name', 'category']
    list_filter = ['category', 'country']


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ['name', 'risk_multiplier']
    search_fields = ['name']


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ['name', 'code', 'risk_score']
    search_fields = ['name', 'code']
    list_filter = ['risk_score']


@admin.register(UserBehaviorProfile)
class UserBehaviorProfileAdmin(admin.ModelAdmin):
    list_display = ['user_id', 'avg_transaction_amount', 'transaction_count',
                   'fraud_count', 'usual_country', 'profile_updated_at']
    search_fields = ['user_id', 'usual_country']
    list_filter = ['usual_country']


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ['transaction_id', 'user_id', 'amount', 'risk_level',
                   'status', 'timestamp']
    list_filter = ['risk_level', 'status', 'is_foreign', 'is_night', 'timestamp']
    search_fields = ['transaction_id', 'user_id', 'merchant']
    readonly_fields = ['transaction_id', 'timestamp']
    date_hierarchy = 'timestamp'


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ['transaction', 'risk_level', 'risk_score', 'status', 'created_at']
    list_filter = ['risk_level', 'status', 'created_at']
    search_fields = ['transaction__transaction_id', 'message']
    date_hierarchy = 'created_at'


@admin.register(FraudCase)
class FraudCaseAdmin(admin.ModelAdmin):
    list_display = ['case_id', 'title', 'status', 'priority',
                   'assigned_to', 'created_at']
    list_filter = ['status', 'priority']
    search_fields = ['case_id', 'title', 'description']
    date_hierarchy = 'created_at'


@admin.register(ActionLog)
class ActionLogAdmin(admin.ModelAdmin):
    list_display = ['user', 'action_type', 'description', 'created_at']
    list_filter = ['action_type', 'created_at']
    search_fields = ['user__username', 'description']
    date_hierarchy = 'created_at'
    readonly_fields = ['created_at']


@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ['name', 'uploaded_at', 'row_count', 'column_count']
    search_fields = ['name']
    list_filter = ['uploaded_at']


@admin.register(TrainedModel)
class TrainedModelAdmin(admin.ModelAdmin):
    list_display = ['name', 'model_type', 'created_at', 'accuracy', 'f1_score',
                   'auc_score', 'pr_auc', 'is_active']
    search_fields = ['name']
    list_filter = ['created_at', 'is_active', 'model_type']


@admin.register(Prediction)
class PredictionAdmin(admin.ModelAdmin):
    list_display = ['id', 'transaction', 'prediction', 'fraud_probability',
                    'risk_level', 'model_used', 'created_at']
    list_filter = ['prediction', 'risk_level', 'model_used', 'created_at']
    search_fields = ['transaction__transaction_id']


@admin.register(SystemLog)
class SystemLogAdmin(admin.ModelAdmin):
    list_display = ['level', 'message', 'module', 'created_at']
    list_filter = ['level', 'created_at']
    search_fields = ['message', 'module']
    date_hierarchy = 'created_at'

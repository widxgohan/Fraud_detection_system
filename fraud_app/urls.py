# """
# URL Configuration for Fraud Detection App.
# """

# from django.urls import path
# from . import views

# app_name = 'fraud_app'

# urlpatterns = [
#     # Root
#     path('', views.index, name='index'),

#     # Authentication
#     path('login/', views.login_view, name='login'),
#     path('logout/', views.logout_view, name='logout'),

#     # Fraud Analyst Dashboard
#     path('alerts/', views.fraud_alerts, name='fraud_alerts'),
#     path('transactions/', views.transactions_list, name='transactions'),
#     path('transaction/<str:transaction_id>/', views.transaction_detail, name='transaction_detail'),
#     path('transaction/<str:transaction_id>/add-to-case/', views.add_to_case, name='add_to_case'),
#     path('transaction/<str:transaction_id>/action/', views.transaction_action, name='transaction_action'),
#     path('transactions/bulk-action/', views.bulk_action, name='bulk_action'),

#     # Case Management
#     path('cases/', views.cases_list, name='cases'),
#     path('case/create/', views.create_case, name='create_case'),
#     path('case/<str:case_id>/', views.case_detail, name='case_detail'),
#     path('case/<str:case_id>/action/', views.case_action, name='case_action'),

#     # Audit Trail (Admin only)
#     path('audit-trail/', views.audit_trail, name='audit_trail'),

#     # Developer Dashboard
#     path('developer/', views.developer_dashboard, name='developer_dashboard'),
#     path('developer/generator/', views.generator_control, name='generator_control'),

#     # Original ML Pipeline Views
#     path('upload/', views.upload, name='upload'),
#     path('upload/status/', views.upload_status, name='upload_status'),
#     path('train/', views.train, name='train'),
#     path('dashboard/', views.dashboard, name='dashboard'),
#     path('predict/', views.predict, name='predict'),
#     path('predict/result/', views.predict_result, name='predict_result'),
#     path('download-model/', views.download_model, name='download_model'),

#     # API Endpoints
#     path('api/predict/', views.api_predict, name='api_predict'),
#     path('api/transactions/', views.api_transactions, name='api_transactions'),
#     path('api/fraud-alerts/', views.api_fraud_alerts, name='api_fraud_alerts'),
#     path('api/action/', views.api_action, name='api_action'),
#     path('api/cases/', views.api_cases, name='api_cases'),

#      path('alerts/stats/', views.fraud_alerts_stats, name='fraud_alerts_stats'),
# ]

"""
URL Configuration for Fraud Detection App.
"""

from django.urls import path
from . import views

app_name = 'fraud_app'

urlpatterns = [
    # Root
    path('', views.index, name='index'),

    # Authentication
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Fraud Analyst Dashboard
    path('alerts/', views.fraud_alerts, name='fraud_alerts'),
    path('alerts/stats/', views.fraud_alerts_stats, name='fraud_alerts_stats'),
    path('analyst/live/', views.analyst_live, name='analyst_live'),
    path('analyst/upload/', views.analyst_upload, name='analyst_upload'),
    path('analyst/upload/status/', views.analyst_upload_status, name='analyst_upload_status'),
    path('transactions/', views.transactions_list, name='transactions'),
    path('transaction/<str:transaction_id>/', views.transaction_detail, name='transaction_detail'),
    path('transaction/<str:transaction_id>/add-to-case/', views.add_to_case, name='add_to_case'),
    path('transaction/<str:transaction_id>/action/', views.transaction_action, name='transaction_action'),
    path('transactions/bulk-action/', views.bulk_action, name='bulk_action'),

    # Case Management
    path('cases/', views.cases_list, name='cases'),
    path('case/create/', views.create_case, name='create_case'),
    path('case/<str:case_id>/', views.case_detail, name='case_detail'),
    path('case/<str:case_id>/action/', views.case_action, name='case_action'),

    # Audit Trail (Admin only)
    path('audit-trail/', views.audit_trail, name='audit_trail'),

    # Developer Dashboard
    path('developer/', views.developer_dashboard, name='developer_dashboard'),
    path('developer/generator/', views.generator_control, name='generator_control'),

    # Upload / Train / Predict
    path('upload/', views.upload, name='upload'),
    path('upload/status/', views.upload_status, name='upload_status'),
    path('upload/reuse/', views.reuse_dataset, name='reuse_dataset'),
    path('analyst/reuse-dataset/', views.analyst_reuse_dataset, name='analyst_reuse_dataset'),
    path('train/', views.train, name='train'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('predict/', views.predict, name='predict'),
    path('predict/result/', views.predict_result, name='predict_result'),
    path('download-model/', views.download_model, name='download_model'),

    # API Endpoints
    path('api/predict/', views.api_predict, name='api_predict'),
    path('api/transactions/', views.api_transactions, name='api_transactions'),
    path('api/fraud-alerts/', views.api_fraud_alerts, name='api_fraud_alerts'),
    path('api/live-alerts/', views.api_live_alerts, name='api_live_alerts'),
    path('api/live-control/', views.api_live_control, name='api_live_control'),
    path('api/live/start/', views.api_live_start, name='api_live_start'),
    path('api/live/stop/', views.api_live_stop, name='api_live_stop'),
    path('api/live/reset/', views.api_live_reset, name='api_live_reset'),
    path('api/live/data/', views.api_live_data, name='api_live_data'),
    path('api/live/action/', views.api_live_action, name='api_live_action'),
    path('api/action/', views.api_action, name='api_action'),
    path('api/cases/', views.api_cases, name='api_cases'),
]

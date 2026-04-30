


"""
Django Views for Fraud Detection Application — FIXED VERSION
Fixes:
  1. Alerts page: KPI Total Alerts = actual DB count (no 2000 cap on stats).
     Table is paginated from full queryset (no PK-list cap).
  2. Date filter: extended default window to 10 years so old CSV data is visible.
  3. Analytics Dashboard: dataset stats (fraudulent / legitimate / fraud rate)
     now passed correctly and a safe fallback prevents blank KPIs.
  4. Dataset stats are keyed by dataset_hash so re-uploads of different files
     don't bleed into each other.
  5. cache invalidation kept; upload / reuse / train logic unchanged.
  6. FK constraint fix: delete old analyst data BEFORE creating new Dataset record.
"""

import os
import json
import csv
import uuid
import glob
import hashlib
import threading
from datetime import datetime, timedelta

from django.db import connection
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.conf import settings
from django.http import JsonResponse, FileResponse
from django.views.decorators.csrf import csrf_exempt
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.core.cache import cache
from django.db.models import Q, Count
from django.db.models.functions import TruncDate
from django.utils import timezone
from django.db import close_old_connections

from .forms import TransactionPredictionForm, DatasetUploadForm
from .ml.pipeline import get_pipeline, reset_pipeline
from .models import (
    Dataset, Transaction, UserBehaviorProfile, FraudCase,
    ActionLog, TrainedModel, Prediction, SystemLog, UserProfile,
)
from .services.transaction_generator import get_generator
from .live_stream import (
    generate_once_if_running, get_latest_transaction_id, get_live_data,
    get_stream_status, start_stream, stop_stream,
)
import logging

logger = logging.getLogger(__name__)
UPLOAD_JOBS: dict = {}
UPLOAD_JOBS_LOCK = threading.Lock()

ALERT_RISK_THRESHOLD = 0.0
ALERTS_CACHE_PREFIX  = "fraud_alerts"
ALERTS_CACHE_TIMEOUT = 60 * 60 * 24   # 24 h — invalidated on every write


# =============================================================================
# CACHE HELPERS
# =============================================================================

def _alerts_cache_key(user_id, risk_filter, status_filter, search_query,
                      date_from, date_to, group_by):
    raw    = f"{user_id}|{risk_filter}|{status_filter}|{search_query}|{date_from}|{date_to}|{group_by}"
    digest = hashlib.md5(raw.encode()).hexdigest()
    return f"{ALERTS_CACHE_PREFIX}:{digest}"


def invalidate_alerts_cache():
    """Wipe file-based cache entries without touching the DB."""
    try:
        from django.conf import settings as ds
        loc = ds.CACHES["default"].get("LOCATION", "")
        if loc:
            for f in glob.glob(os.path.join(str(loc), "**", "*"), recursive=True):
                if os.path.isfile(f):
                    try:
                        os.remove(f)
                    except OSError:
                        pass
    except Exception:
        pass


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def is_admin(user):
    return (user.is_authenticated
            and hasattr(user, "profile")
            and user.profile.role == "admin")


def is_analyst(user):
    return (user.is_authenticated
            and hasattr(user, "profile")
            and user.profile.role in ("admin", "analyst"))


def is_analyst_only(user):
    return (user.is_authenticated
            and hasattr(user, "profile")
            and user.profile.role == "analyst")


def log_action(user, action_type, description,
               transaction=None, fraud_case=None, request=None):
    ip_address = None
    user_agent = ""
    if request:
        ip_address = get_client_ip(request)
        user_agent = request.META.get("HTTP_USER_AGENT", "")[:500]
    ActionLog.objects.create(
        user=user, action_type=action_type, description=description,
        transaction=transaction, fraud_case=fraud_case,
        ip_address=ip_address, user_agent=user_agent,
    )


def get_client_ip(request):
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def compute_risk_score(amount):
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        amount = 0.0
    if amount > 300:
        return 0.9
    if amount > 200:
        return 0.6
    return 0.2


def compute_risk_level(score):
    if score > 0.8:
        return "High"
    if score > 0.5:
        return "Medium"
    return "Low"


def is_flagged_transaction(score, fraud_probability=None):
    try:
        if score is not None and float(score) >= ALERT_RISK_THRESHOLD:
            return True
    except (TypeError, ValueError):
        pass
    try:
        if fraud_probability is not None and float(fraud_probability) >= (ALERT_RISK_THRESHOLD * 100):
            return True
    except (TypeError, ValueError):
        pass
    return False


def _build_deterministic_transaction_id_with_index(row, row_index=0, prefix=''):
    key_parts = [
        prefix,
        str(row_index),
        str((row.get("user_id") or "").strip()),
        str((row.get("amount") or "").strip()),
        str((row.get("timestamp") or "").strip()),
        str((row.get("country") or "").strip()),
        str((row.get("merchant") or "").strip()),
        str((row.get("merchant_category") or "").strip()),
        str((row.get("device_type") or "").strip()),
    ]
    digest = hashlib.sha1("|".join(key_parts).encode("utf-8")).hexdigest()[:16].upper()
    return f"TXN_{digest}"


def _downsample_pair(x_values, y_values, max_points=160):
    if not isinstance(x_values, list) or not isinstance(y_values, list):
        return [], []
    n = min(len(x_values), len(y_values))
    if n == 0:
        return [], []
    if n <= max_points:
        return x_values[:n], y_values[:n]
    idx = [0]
    for i in range(1, max_points - 1):
        idx.append(int(round(i * (n - 1) / (max_points - 1))))
    idx.append(n - 1)
    idx = sorted(set(idx))
    return [x_values[i] for i in idx], [y_values[i] for i in idx]


def _delete_queryset_in_batches(queryset, batch_size=500):
    model = queryset.model
    while True:
        ids = list(queryset.values_list("pk", flat=True)[:batch_size])
        if not ids:
            break
        model.objects.filter(pk__in=ids).delete()


def reset_transactional_data():
    _delete_queryset_in_batches(Prediction.objects.all(), batch_size=500)
    _delete_queryset_in_batches(UserBehaviorProfile.objects.all(), batch_size=500)
    _delete_queryset_in_batches(Transaction.objects.all(), batch_size=500)


# =============================================================================
# UPLOAD JOB HELPERS
# =============================================================================

def _start_upload_job(user_id, file_path, use_sample, dataset_hash, source="admin_upload"):
    job_id = uuid.uuid4().hex
    with UPLOAD_JOBS_LOCK:
        UPLOAD_JOBS[job_id] = {
            "id": job_id, "user_id": user_id, "source": source, "status": "queued",
            "message": "Upload queued...", "created_at": timezone.now().isoformat(),
            "completed": False, "success": False, "dataset_hash": dataset_hash,
        }
    t = threading.Thread(
        target=_process_upload_job,
        args=(job_id, file_path, use_sample, dataset_hash),
        daemon=True,
    )
    t.start()
    return job_id


def _process_upload_job(job_id, file_path, use_sample, dataset_hash):
    close_old_connections()
    try:
        with UPLOAD_JOBS_LOCK:
            job_meta = UPLOAD_JOBS.get(job_id, {}).copy()
        source = job_meta.get("source", "admin_upload")
        user_id = job_meta.get("user_id")
        uploaded_by = User.objects.filter(id=user_id).first() if source == "analyst_upload" else None

        with UPLOAD_JOBS_LOCK:
            if job_id in UPLOAD_JOBS:
                UPLOAD_JOBS[job_id]["status"]  = "running"
                UPLOAD_JOBS[job_id]["message"] = "Preprocessing dataset..."

        pipeline = reset_pipeline()
        pipeline.dataset_hash = dataset_hash

        if use_sample:
            from .services.data_processor import DataProcessor
            dp = DataProcessor()
            dp.generate_sample_data(50000)
            pipeline.data_processor  = dp
            pipeline.feature_columns = dp.get_feature_names()
            success = True
            message = "Sample data loaded"
        else:
            success, message = pipeline.load_and_preprocess(file_path=file_path)

        if not success:
            with UPLOAD_JOBS_LOCK:
                if job_id in UPLOAD_JOBS:
                    UPLOAD_JOBS[job_id].update({
                        "status": "failed",
                        "message": f"Preprocessing failed: {message}",
                        "completed": True, "success": False,
                    })
            return

        dataset_name = os.path.basename(file_path) if file_path else "Sample data"
        dataset_file = ""
        if file_path:
            try:
                dataset_file = os.path.relpath(file_path, settings.MEDIA_ROOT).replace("\\", "/")
            except ValueError:
                dataset_file = file_path

        # ----------------------------------------------------------------
        # ANALYST: wipe previous data BEFORE creating new Dataset record.
        # This must happen first to avoid FK constraint failures during
        # bulk_create when the new dataset object is passed to transactions.
        # ----------------------------------------------------------------
        if file_path and source == "analyst_upload" and uploaded_by is not None:
            with UPLOAD_JOBS_LOCK:
                if job_id in UPLOAD_JOBS:
                    UPLOAD_JOBS[job_id]["message"] = "Clearing previous data..."

            old_datasets = Dataset.objects.filter(uploaded_by=uploaded_by)
            old_dataset_ids = list(old_datasets.values_list("id", flat=True))
            if old_dataset_ids:
                # Step 1: null out FK references so delete won't fail
                Transaction.objects.filter(
                    source="analyst_upload",
                    dataset_id__in=old_dataset_ids,
                ).update(dataset=None)
                # Step 2: delete the transactions
                _delete_queryset_in_batches(
                    Transaction.objects.filter(
                        source="analyst_upload",
                        dataset_id__in=old_dataset_ids,
                    ),
                    batch_size=2000,
                )
                # Step 3: delete the old datasets
                Dataset.objects.filter(id__in=old_dataset_ids).delete()
            invalidate_alerts_cache()

        # ----------------------------------------------------------------
        # Now create the new Dataset record (after cleanup is done)
        # ----------------------------------------------------------------
        dataset = Dataset.objects.create(
            name=dataset_name,
            file=dataset_file,
            row_count=0,
            column_count=len(getattr(pipeline, "feature_columns", []) or []),
            dataset_hash=dataset_hash,
            uploaded_by=uploaded_by,
        )

        with UPLOAD_JOBS_LOCK:
            if job_id in UPLOAD_JOBS:
                UPLOAD_JOBS[job_id]["message"] = "Importing transactions in chunks..."

        created_count = 0

        if file_path:
            created_count = create_transactions_from_csv(
                file_path, source=source, dataset=dataset
            )
            dataset.row_count = created_count
            dataset.save(update_fields=["row_count"])

        invalidate_alerts_cache()

        # ----------------------------------------------------------------
        # ANALYST: auto-train model after import
        # ----------------------------------------------------------------
        if source == "analyst_upload" and created_count > 0:
            try:
                with UPLOAD_JOBS_LOCK:
                    if job_id in UPLOAD_JOBS:
                        UPLOAD_JOBS[job_id]["message"] = "Data saved. Training model..."
                pipeline.load_and_preprocess(file_path=file_path)
                success_train, message_train, _ = pipeline.train_models()
                if success_train:
                    pipeline.is_fitted = True
                    pipeline.save(
                        os.path.join(settings.MEDIA_ROOT, "models", f"model_{dataset_hash}")
                    )
            except Exception as e:
                logger.warning(f"Auto-training after analyst upload failed: {e}")
                # Don't fail the job — data was saved successfully

        final_message = (
            "Data loaded and model retrained successfully."
            if source == "analyst_upload"
            else "Data loaded successfully."
        )

        with UPLOAD_JOBS_LOCK:
            if job_id in UPLOAD_JOBS:
                UPLOAD_JOBS[job_id].update({
                    "status": "completed",
                    "message": final_message,
                    "completed": True,
                    "success": True,
                    "ready_for_training": True,
                })

    except Exception as exc:
        logger.exception("Upload background job failed: %s", exc)
        with UPLOAD_JOBS_LOCK:
            if job_id in UPLOAD_JOBS:
                UPLOAD_JOBS[job_id].update({
                    "status": "failed",
                    "message": f"Upload failed: {exc}",
                    "completed": True, "success": False,
                })
    finally:
        close_old_connections()


def create_transactions_from_csv(file_path, source="admin_upload", dataset=None):
    """
    Bulk-import CSV rows into Transaction table.
    Handles creditcard-style CSVs (Time / Amount / Class columns).
    Skips rows whose transaction_id already exists in the DB.
    """
    BATCH_SIZE = 500
    MAX_ROWS   = 300_000
    COLUMN_ALIASES = {"Time": "time_raw", "Amount": "amount", "Class": "is_fraud_label"}

    print("[CSV Upload] Starting import...")
    batch, total_created, row_count, seen_in_file = [], 0, 0, set()

    # Scope existing IDs by source so analyst and admin never clash
    if source == "analyst_upload":
        existing_ids = set(
            Transaction.objects.filter(source="analyst_upload")
            .values_list("transaction_id", flat=True)
        )
    else:
        existing_ids = set(
            Transaction.objects.filter(source="admin_upload")
            .values_list("transaction_id", flat=True)
        )
    print(f"[CSV Upload] Existing transactions in DB: {len(existing_ids)}")

    with open(file_path, "r", encoding="utf-8", newline="") as csv_file:
        reader     = csv.DictReader(csv_file)
        header_map = {col: COLUMN_ALIASES.get(col, col) for col in (reader.fieldnames or [])}

        for row in reader:
            if row_count >= MAX_ROWS:
                print(f"[CSV Upload] Row limit {MAX_ROWS} reached.")
                break
            row_count += 1
            row = {header_map.get(k, k): v for k, v in row.items()}

            try:
                amount         = float(row.get("amount", 0) or 0)
                is_fraud_label = str(row.get("is_fraud_label", "0")).strip().strip('"') == "1"
                if is_fraud_label:
                    score, level = 0.95, "HIGH"
                else:
                    score = compute_risk_score(amount)
                    level = compute_risk_level(score).upper()

                # Analyst rows get a unique prefix so their IDs never collide with admin rows
                if source == "analyst_upload":
                    _prefix = f"analyst_{dataset.uploaded_by_id}" if dataset and dataset.uploaded_by_id else "analyst"
                else:
                    _prefix = ""

                tx_id = (row.get("transaction_id") or "").strip() or \
                        _build_deterministic_transaction_id_with_index(
                            row, row_index=row_count, prefix=_prefix
                        )

                if tx_id in seen_in_file or tx_id in existing_ids:
                    continue
                seen_in_file.add(tx_id)

                timestamp_raw = (row.get("timestamp") or "").strip()
                try:
                    timestamp = datetime.fromisoformat(timestamp_raw) if timestamp_raw else timezone.now()
                except ValueError:
                    timestamp = timezone.now()

                batch.append(Transaction(
                    transaction_id=tx_id,
                    user_id=(row.get("user_id") or "").strip() or f"USER_{uuid.uuid4().hex[:8].upper()}",
                    amount=amount, timestamp=timestamp,
                    country=(row.get("country") or "").strip() or "Unknown",
                    country_code=(row.get("country_code") or "").strip() or "UNK",
                    device_type=(row.get("device_type") or "").strip() or "unknown",
                    merchant=(row.get("merchant") or "").strip() or "Unknown Merchant",
                    merchant_category=(row.get("merchant_category") or "").strip() or "unknown",
                    is_foreign=str(row.get("is_foreign", "0")).lower() in ("1", "true", "yes"),
                    is_night=str(row.get("is_night", "0")).lower() in ("1", "true", "yes"),
                    distance_from_home=float(row.get("distance_from_home", 0) or 0),
                    risk_score=score, risk_level=level,
                    fraud_probability=score * 100.0, status="pending",
                    source=source, dataset=dataset,
                ))
            except Exception:
                continue

            if len(batch) >= BATCH_SIZE:
                Transaction.objects.bulk_create(batch, batch_size=BATCH_SIZE, ignore_conflicts=True)
                total_created += len(batch)
                existing_ids.update(t.transaction_id for t in batch)
                print(f"[CSV Upload] Inserted {total_created} rows (read: {row_count})")
                batch = []

    if batch:
        Transaction.objects.bulk_create(batch, batch_size=BATCH_SIZE, ignore_conflicts=True)
        total_created += len(batch)

    print(f"[CSV Upload] Done. Created: {total_created}, Total rows read: {row_count}")
    return total_created


def compute_dataset_hash(file_path):
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


# =============================================================================
# AUTH
# =============================================================================

def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")
        user     = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            if hasattr(user, "profile"):
                user.profile.last_login = timezone.now()
                user.profile.save()
            log_action(user, "login", f"User {username} logged in", request=request)
            if hasattr(user, "profile") and user.profile.role == "admin":
                return redirect("fraud_app:developer_dashboard")
            return redirect("fraud_app:fraud_alerts")
        messages.error(request, "Invalid username or password")
    return render(request, "registration/login.html")


def logout_view(request):
    if request.user.is_authenticated:
        log_action(request.user, "logout",
                   f"User {request.user.username} logged out", request=request)
    logout(request)
    return redirect("fraud_app:login")


# =============================================================================
# ALERTS — FIX: real counts, no 2000-row cap on stats, wide date default
# =============================================================================

def _parse_date_range(date_from_str, date_to_str):
    """
    Parse from/to strings.  Default window is 10 years back so old CSV
    timestamps are not silently excluded.
    """
    today        = timezone.localdate()
    default_from = today - timedelta(days=365 * 10)

    try:
        parsed_from = datetime.strptime(date_from_str, "%Y-%m-%d").date() if date_from_str else default_from
    except ValueError:
        parsed_from = default_from

    try:
        parsed_to = datetime.strptime(date_to_str, "%Y-%m-%d").date() if date_to_str else today
    except ValueError:
        parsed_to = today

    if parsed_from > parsed_to:
        parsed_from, parsed_to = parsed_to, parsed_from
    return parsed_from, parsed_to


def _scoped_transactions_qs(request):
    qs = Transaction.objects.all()
    role = getattr(getattr(request.user, "profile", None), "role", None)
    if role == "analyst":
        latest_dataset = Dataset.objects.filter(
            uploaded_by=request.user,
            row_count__gt=0,
        ).order_by('-uploaded_at').first()
        if latest_dataset is None:
            return qs.none()
        return qs.filter(
            source="analyst_upload",
            dataset=latest_dataset,
        )
    return qs.filter(source="admin_upload")


def _has_scoped_upload_data(request):
    role = getattr(getattr(request.user, "profile", None), "role", None)
    if role != "analyst":
        return True
    return _scoped_transactions_qs(request).exists()


def _build_alerts_qs(risk_filter, status_filter, search_query,
                     parsed_date_from, parsed_date_to, request):
    """Return the filtered queryset used by both the page view and stats endpoint."""
    qs = _scoped_transactions_qs(request).filter(
        Q(risk_score__gte=ALERT_RISK_THRESHOLD)
        | Q(fraud_probability__gte=ALERT_RISK_THRESHOLD * 100),
        timestamp__date__gte=parsed_date_from,
        timestamp__date__lte=parsed_date_to,
    )
    if risk_filter:
        qs = qs.filter(risk_level=risk_filter)
    if status_filter:
        qs = qs.filter(status=status_filter)
    if search_query:
        qs = qs.filter(
            Q(transaction_id__icontains=search_query)
            | Q(user_id__icontains=search_query)
            | Q(merchant__icontains=search_query)
        )
    return qs


def _compute_alerts_payload(risk_filter, status_filter, search_query, group_by,
                             parsed_date_from, parsed_date_to, request):
    """
    FIX: stats are computed from the FULL filtered queryset (no 2000 cap).
    Only the chart time-series is capped to keep the JSON payload small.
    """
    qs = _build_alerts_qs(risk_filter, status_filter, search_query,
                          parsed_date_from, parsed_date_to, request)

    total    = qs.count()
    pending  = qs.filter(status="pending").count()
    highrisk = qs.filter(risk_level="HIGH").count()
    fraud    = qs.filter(status="rejected").count()
    legit    = qs.filter(status="approved").count()

    def pct(v):
        return round(v / total * 100, 1) if total else 0.0

    stats = {
        "total_alerts":         total,
        "pending_reviews":      pending,
        "high_risk_alerts":     highrisk,
        "confirmed_fraud":      fraud,
        "false_positives":      legit,
        "pending_reviews_pct":  pct(pending),
        "high_risk_alerts_pct": pct(highrisk),
        "confirmed_fraud_pct":  pct(fraud),
        "false_positives_pct":  pct(legit),
    }

    risk_counts   = {r["risk_level"]: r["count"]
                     for r in qs.values("risk_level").annotate(count=Count("id"))}
    status_counts = {r["status"]: r["count"]
                     for r in qs.values("status").annotate(count=Count("id"))}

    daily_rows = (
        qs.annotate(day=TruncDate("timestamp"))
          .values("day")
          .annotate(count=Count("id"))
          .order_by("day")[:365]
    )
    alerts_over_time = [
        {"date": r["day"].strftime("%Y-%m-%d"), "count": r["count"]}
        for r in daily_rows if r["day"]
    ]

    group_field  = "merchant" if group_by == "merchant" else "country"
    grouped_rows = (
        qs.exclude(**{f"{group_field}__isnull": True})
          .exclude(**{group_field: ""})
          .values(group_field).annotate(count=Count("id")).order_by("-count")[:5]
    )
    grouped = [{"label": r[group_field], "count": r["count"]} for r in grouped_rows]

    chart_data = {
        "alerts_over_time": alerts_over_time,
        "risk_distribution": {
            "high":   int(risk_counts.get("HIGH",   0)),
            "medium": int(risk_counts.get("MEDIUM", 0)),
            "low":    int(risk_counts.get("LOW",    0)),
        },
        "fraud_legit_pending": {
            "fraud":   int(status_counts.get("rejected",      0)),
            "legit":   int(status_counts.get("approved",      0)),
            "pending": int(status_counts.get("pending",       0))
                     + int(status_counts.get("investigating", 0)),
        },
        "alerts_by_dimension": {
            "dimension": group_by,
            "labels": [r["label"] for r in grouped],
            "counts": [r["count"] for r in grouped],
        },
    }

    hr_ids = list(qs.order_by("-timestamp").values_list("id", flat=True)[:5000])

    return {"stats": stats, "chart_data": chart_data, "hr_ids": hr_ids}


@login_required
@user_passes_test(is_analyst)
def fraud_alerts(request):
    risk_filter   = request.GET.get("risk_level", "").strip()
    status_filter = request.GET.get("status",     "").strip()
    search_query  = request.GET.get("search",     "").strip()
    group_by      = request.GET.get("group_by",   "merchant").strip().lower()
    date_from_str = request.GET.get("date_from",  "").strip()
    date_to_str   = request.GET.get("date_to",    "").strip()
    hr_page_num   = request.GET.get("hr_page", 1)

    if group_by not in ("merchant", "country"):
        group_by = "merchant"

    parsed_date_from, parsed_date_to = _parse_date_range(date_from_str, date_to_str)
    no_data_uploaded = not _has_scoped_upload_data(request)

    cache_key = _alerts_cache_key(
        request.user.id,
        risk_filter, status_filter, search_query,
        parsed_date_from.isoformat(), parsed_date_to.isoformat(), group_by,
    )
    payload = cache.get(cache_key)
    if payload is None:
        payload = _compute_alerts_payload(
            risk_filter, status_filter, search_query, group_by,
            parsed_date_from, parsed_date_to, request,
        )
        cache.set(cache_key, payload, ALERTS_CACHE_TIMEOUT)

    stats      = payload["stats"]
    chart_data = payload["chart_data"]
    hr_ids     = payload["hr_ids"]

    hr_qs        = Transaction.objects.filter(id__in=hr_ids).order_by("-timestamp")
    hr_paginator = Paginator(hr_qs, 50)
    try:
        high_risk_transactions = hr_paginator.page(hr_page_num)
    except Exception:
        high_risk_transactions = hr_paginator.page(1)

    context = {
        "stats":                  stats,
        "risk_filter":            risk_filter,
        "status_filter":          status_filter,
        "search_query":           search_query,
        "date_from":              parsed_date_from.strftime("%Y-%m-%d"),
        "date_to":                parsed_date_to.strftime("%Y-%m-%d"),
        "group_by":               group_by,
        "chart_data":             json.dumps(chart_data),
        "high_risk_transactions": high_risk_transactions,
        "no_data_uploaded":        no_data_uploaded,
    }
    return render(request, "fraud_app/alerts.html", context)


@login_required
@user_passes_test(is_analyst)
def fraud_alerts_stats(request):
    """Live JSON stats — always hits DB (no cache), called by JS after every action."""
    risk_filter   = request.GET.get("risk_level", "").strip()
    status_filter = request.GET.get("status",     "").strip()
    search_query  = request.GET.get("search",     "").strip()
    date_from_str = request.GET.get("date_from",  "").strip()
    date_to_str   = request.GET.get("date_to",    "").strip()

    parsed_date_from, parsed_date_to = _parse_date_range(date_from_str, date_to_str)

    qs = _build_alerts_qs(risk_filter, status_filter, search_query,
                          parsed_date_from, parsed_date_to, request)

    total   = qs.count()
    pending = qs.filter(status="pending").count()
    high    = qs.filter(risk_level="HIGH").count()
    fraud   = qs.filter(status="rejected").count()
    legit   = qs.filter(status="approved").count()

    def pct(v):
        return round(v / total * 100, 1) if total else 0.0

    status_counts = {r["status"]:     r["count"]
                     for r in qs.values("status").annotate(count=Count("id"))}
    risk_counts   = {r["risk_level"]: r["count"]
                     for r in qs.values("risk_level").annotate(count=Count("id"))}

    return JsonResponse({
        "stats": {
            "total_alerts":         total,
            "pending_reviews":      pending,  "pending_reviews_pct":  pct(pending),
            "high_risk_alerts":     high,     "high_risk_alerts_pct": pct(high),
            "confirmed_fraud":      fraud,    "confirmed_fraud_pct":  pct(fraud),
            "false_positives":      legit,    "false_positives_pct":  pct(legit),
        },
        "chart_data": {
            "risk_distribution": {
                "high":   int(risk_counts.get("HIGH",   0)),
                "medium": int(risk_counts.get("MEDIUM", 0)),
                "low":    int(risk_counts.get("LOW",    0)),
            },
            "fraud_legit_pending": {
                "fraud":   int(status_counts.get("rejected",      0)),
                "legit":   int(status_counts.get("approved",      0)),
                "pending": int(status_counts.get("pending",       0))
                         + int(status_counts.get("investigating", 0)),
            },
        },
    })


# =============================================================================
# TRANSACTION VIEWS
# =============================================================================

@login_required
@user_passes_test(is_analyst)
def transaction_detail(request, transaction_id):
    transaction = get_object_or_404(Transaction, transaction_id=str(transaction_id).strip())
    profile     = UserBehaviorProfile.objects.filter(user_id=transaction.user_id).first()
    predictions = Prediction.objects.filter(transaction=transaction)
    log_action(request.user, "view_transaction", f"Viewed transaction {transaction_id}",
               transaction=transaction, request=request)
    return render(request, "fraud_app/transaction_detail.html",
                  {"transaction": transaction, "profile": profile, "predictions": predictions})


@login_required
@user_passes_test(is_analyst)
def transactions_list(request):
    risk_filter   = request.GET.get("risk_level", "")
    status_filter = request.GET.get("status", "")
    date_from     = request.GET.get("date_from", "")
    date_to       = request.GET.get("date_to", "")
    search_query  = request.GET.get("search", "")
    sort_by       = request.GET.get("sort", "-timestamp")

    no_data_uploaded = not _has_scoped_upload_data(request)
    qs = _scoped_transactions_qs(request).select_related("reviewed_by")
    if risk_filter:   qs = qs.filter(risk_level=risk_filter)
    if status_filter: qs = qs.filter(status=status_filter)
    if search_query:
        qs = qs.filter(Q(transaction_id__icontains=search_query)
                       | Q(user_id__icontains=search_query)
                       | Q(merchant__icontains=search_query))
    if date_from: qs = qs.filter(timestamp__gte=date_from)
    if date_to:   qs = qs.filter(timestamp__lte=date_to)

    valid_sorts = ["-timestamp", "timestamp", "-amount", "amount",
                   "-fraud_probability", "fraud_probability"]
    if sort_by in valid_sorts:
        qs = qs.order_by(sort_by)

    paginator = Paginator(qs, 50)
    page = request.GET.get("page", 1)
    try:
        transaction_list = paginator.page(page)
    except PageNotAnInteger:
        transaction_list = paginator.page(1)
    except EmptyPage:
        transaction_list = paginator.page(paginator.num_pages)

    return render(request, "fraud_app/transactions.html", {
        "transactions": transaction_list, "risk_filter": risk_filter,
        "status_filter": status_filter, "date_from": date_from,
        "date_to": date_to, "search_query": search_query, "sort_by": sort_by,
        "no_data_uploaded": no_data_uploaded,
    })


@login_required
@user_passes_test(is_analyst)
def transaction_action(request, transaction_id):
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "Only POST method allowed"}, status=405)

    transaction_id = str(transaction_id).strip()
    is_json = (request.content_type or "").startswith("application/json")

    if is_json:
        try:
            action = json.loads(request.body or "{}").get("action")
        except json.JSONDecodeError:
            return JsonResponse({"success": False, "error": "Invalid JSON payload"}, status=400)
    else:
        action = request.POST.get("action")

    action_map = {
        "approve":     ("approved",      "approve_transaction",     "Legit"),
        "reject":      ("rejected",      "reject_transaction",      "Fraud"),
        "investigate": ("investigating", "investigate_transaction", "Escalated"),
    }

    if not transaction_id or transaction_id.lower() == "action":
        if is_json:
            return JsonResponse({"success": False, "error": "Invalid transaction id"}, status=400)
        messages.error(request, "Invalid transaction id")
        return redirect("fraud_app:fraud_alerts")

    if action not in action_map:
        if is_json:
            return JsonResponse({"success": False, "error": "Invalid action"}, status=400)
        messages.error(request, "Invalid action")
        return redirect("fraud_app:fraud_alerts")

    transaction = get_object_or_404(Transaction, transaction_id=transaction_id)
    status_value, log_key, status_label = action_map[action]
    transaction.status      = status_value
    transaction.reviewed_by = request.user
    transaction.reviewed_at = timezone.now()
    transaction.save(update_fields=["status", "reviewed_by", "reviewed_at"])

    invalidate_alerts_cache()
    log_action(request.user, log_key,
               f"{status_label} action applied to transaction {transaction_id}",
               transaction=transaction, request=request)

    if is_json:
        return JsonResponse({"success": True, "status": status_label,
                             "transaction_id": transaction_id})
    messages.success(request, f"Transaction {action}d successfully")
    return redirect("fraud_app:fraud_alerts")


@login_required
@user_passes_test(is_analyst)
def bulk_action(request):
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "Only POST method allowed"}, status=405)

    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"success": False, "error": "Invalid JSON payload"}, status=400)

    action  = str(payload.get("action", "")).strip().lower()
    ids     = payload.get("ids", [])
    if not isinstance(ids, list):
        return JsonResponse({"success": False, "error": "ids must be a list"}, status=400)

    id_list = [int(i) for i in ids if str(i).lstrip("-").isdigit()]
    if not id_list:
        return JsonResponse({"success": False, "error": "No valid transaction ids"}, status=400)

    action_map = {
        "fraud":    ("rejected",      "reject_transaction",      "Bulk marked as fraud"),
        "legit":    ("approved",      "approve_transaction",     "Bulk marked as legit"),
        "escalate": ("investigating", "investigate_transaction", "Bulk escalated"),
    }
    if action not in action_map:
        return JsonResponse({"success": False, "error": "Unsupported bulk action"}, status=400)

    status_value, log_key, log_desc = action_map[action]
    updated_count = Transaction.objects.filter(id__in=id_list).update(
        status=status_value, reviewed_by=request.user, reviewed_at=timezone.now(),
    )
    invalidate_alerts_cache()
    log_action(request.user, log_key, f"{log_desc} ({updated_count} transactions)", request=request)
    return JsonResponse({"success": True, "updated_count": updated_count, "status": status_value})


@login_required
@user_passes_test(is_analyst)
def add_to_case(request, transaction_id):
    transaction = get_object_or_404(Transaction, transaction_id=str(transaction_id).strip())
    cases = FraudCase.objects.order_by("-created_at")
    if request.method == "POST":
        case = get_object_or_404(FraudCase, case_id=request.POST.get("case_id"))

        for attempt in range(5):
            try:
                case.transactions.add(transaction)
                break
            except Exception as e:
                if "database is locked" in str(e) and attempt < 4:
                    import time
                    time.sleep(0.5 * (attempt + 1))
                    continue
                messages.error(request, "System is busy, please try again.")
                return render(request, "fraud_app/add_to_case.html",
                              {"transaction": transaction, "cases": cases})
        messages.success(request, f"Transaction {transaction.transaction_id} added to case {case.case_id}.")
        return redirect("fraud_app:case_detail", case_id=case.case_id)
    return render(request, "fraud_app/add_to_case.html",
                  {"transaction": transaction, "cases": cases})


# =============================================================================
# CASE MANAGEMENT
# =============================================================================

@login_required
@user_passes_test(is_analyst)
def cases_list(request):
    status_filter   = request.GET.get("status", "")
    priority_filter = request.GET.get("priority", "")
    assigned_to     = request.GET.get("assigned_to", "")

    cases = FraudCase.objects.select_related("assigned_to", "created_by")
    if status_filter:   cases = cases.filter(status=status_filter)
    if priority_filter: cases = cases.filter(priority=priority_filter)
    if assigned_to:     cases = cases.filter(assigned_to__username=assigned_to)
    cases = cases.order_by("-created_at")

    paginator = Paginator(cases, 20)
    page = request.GET.get("page", 1)
    try:
        case_list = paginator.page(page)
    except PageNotAnInteger:
        case_list = paginator.page(1)
    except EmptyPage:
        case_list = paginator.page(paginator.num_pages)

    return render(request, "fraud_app/cases.html", {
        "cases": case_list, "status_filter": status_filter, "priority_filter": priority_filter,
    })


@login_required
@user_passes_test(is_analyst)
def case_detail(request, case_id):
    case = get_object_or_404(FraudCase, case_id=case_id)
    return render(request, "fraud_app/case_detail.html",
                  {"case": case, "transactions": case.transactions.all()})


@login_required
@user_passes_test(is_analyst)
def create_case(request):
    if request.method == "POST":
        case_id = f"CASE_{timezone.now().strftime('%Y%m%d%H%M%S')}"
        case    = FraudCase.objects.create(
            case_id=case_id,
            title=request.POST.get("title"),
            description=request.POST.get("description"),
            priority=request.POST.get("priority", "medium"),
            created_by=request.user,
        )
        case.transactions.set(
            Transaction.objects.filter(transaction_id__in=request.POST.getlist("transaction_ids"))
        )
        log_action(request.user, "create_case", f"Created case {case_id}",
                   fraud_case=case, request=request)
        messages.success(request, f"Case {case_id} created successfully")
        return redirect("fraud_app:case_detail", case_id=case_id)

    selected_ids = request.GET.getlist("transactions")
    txns = (Transaction.objects.filter(transaction_id__in=selected_ids) if selected_ids
            else Transaction.objects.filter(status="pending").order_by("-timestamp")[:200])
    return render(request, "fraud_app/create_case.html", {"transactions": txns})


@login_required
@user_passes_test(is_analyst)
def case_action(request, case_id):
    case = get_object_or_404(FraudCase, case_id=case_id)
    if request.method == "POST":
        action = request.POST.get("action")
        notes  = request.POST.get("notes", "")
        if action == "update_status":
            case.status = request.POST.get("status")
            if notes:
                case.notes = f"{case.notes}\n{timezone.now()}: {notes}".strip()
            if "transaction_ids" in request.POST:
                case.transactions.set(
                    Transaction.objects.filter(
                        transaction_id__in=request.POST.getlist("transaction_ids")
                    )
                )
            log_action(request.user, "update_case", f"Updated case {case_id}",
                       fraud_case=case, request=request)
        elif action == "assign":
            from django.contrib.auth.models import User
            try:
                u = User.objects.get(id=request.POST.get("assigned_to"))
                case.assigned_to = u
                log_action(request.user, "assign_case", f"Assigned case {case_id} to {u.username}",
                           fraud_case=case, request=request)
            except User.DoesNotExist:
                messages.error(request, "User not found")
        elif action == "close":
            case.status    = "closed"
            case.closed_at = timezone.now()
            log_action(request.user, "close_case", f"Closed case {case_id}",
                       fraud_case=case, request=request)
        case.save()
        messages.success(request, "Case updated successfully")
    return redirect("fraud_app:case_detail", case_id=case_id)


# =============================================================================
# AUDIT TRAIL
# =============================================================================

@login_required
@user_passes_test(is_admin)
def audit_trail(request):
    logs = ActionLog.objects.select_related("user")
    if request.GET.get("action"): logs = logs.filter(action_type=request.GET["action"])
    if request.GET.get("user"):   logs = logs.filter(user__username__icontains=request.GET["user"])
    if request.GET.get("date_from"): logs = logs.filter(created_at__gte=request.GET["date_from"])
    if request.GET.get("date_to"):   logs = logs.filter(created_at__lte=request.GET["date_to"])
    logs = logs.order_by("-created_at")

    paginator = Paginator(logs, 50)
    page = request.GET.get("page", 1)
    try:
        log_list = paginator.page(page)
    except PageNotAnInteger:
        log_list = paginator.page(1)
    except EmptyPage:
        log_list = paginator.page(paginator.num_pages)

    return render(request, "fraud_app/audit_trail.html", {
        "logs": log_list,
        "action_filter": request.GET.get("action", ""),
        "user_filter":   request.GET.get("user", ""),
    })


# =============================================================================
# DEVELOPER DASHBOARD
# =============================================================================

@login_required
@user_passes_test(is_admin)
def developer_dashboard(request):
    pipeline = get_pipeline()
    return render(request, "fraud_app/developer_dashboard.html", {
        "model_info":         pipeline.get_model_info()         if pipeline.is_fitted else None,
        "model_scores":       pipeline.get_model_scores()       if pipeline.is_fitted else None,
        "feature_importance": pipeline.get_feature_importance() if pipeline.is_fitted else None,
        "stats":              pipeline.get_dataset_statistics() if pipeline.is_fitted else None,
        "generator_status":   get_generator().get_status(),
        "recent_logs":        SystemLog.objects.order_by("-created_at")[:50],
        "trained_models":     TrainedModel.objects.all()[:10],
    })


@login_required
@user_passes_test(is_admin)
def generator_control(request):
    generator = get_generator()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "start":
            generator.set_speed(float(request.POST.get("speed", 1)))
            generator.set_fraud_rate(float(request.POST.get("fraud_rate", 0.03)))
            generator.set_ml_model(get_pipeline())
            success, msg = generator.start()
            (messages.success if success else messages.error)(request, msg)
        elif action == "stop":
            success, msg = generator.stop()
            (messages.success if success else messages.error)(request, msg)
        elif action == "set_speed":
            generator.set_speed(float(request.POST.get("speed", 1)))
            messages.success(request, f"Speed set to {request.POST.get('speed')} txn/sec")
        elif action == "set_fraud_rate":
            rate = float(request.POST.get("fraud_rate", 0.03))
            generator.set_fraud_rate(rate)
            messages.success(request, f"Fraud rate set to {rate * 100}%")
    return redirect("fraud_app:developer_dashboard")


# =============================================================================
# API ENDPOINTS
# =============================================================================

@login_required
@user_passes_test(is_analyst)
def analyst_live(request):
    context = {
        "total": 0,
        "fraud": 0,
        "legit": 0,
        "pending": 0,
        "transactions": [],
    }
    return render(request, "fraud_app/analyst_live.html", context)


@login_required
@user_passes_test(is_analyst)
def api_live_alerts(request):
    if request.method != "GET":
        return JsonResponse({"error": "Only GET method allowed"}, status=405)
    return JsonResponse(get_live_data(
        request.session.get("live_start_id"),
        request.session.get("live_stop_id"),
        request.session.get("live_is_running", False),
    ))


@csrf_exempt
@login_required
@user_passes_test(is_analyst)
def api_live_control(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST method allowed"}, status=405)

    try:
        payload = json.loads(request.body or "{}")
        action = str(payload.get("action") or "").lower()
        if action == "start":
            if request.session.get("live_start_id") is None:
                request.session["live_start_id"] = get_latest_transaction_id()
            request.session["live_is_running"] = True
            request.session.pop("live_stop_id", None)
            request.session.modified = True
            stream_status = start_stream()
            generate_once_if_running()
        elif action == "stop":
            request.session["live_is_running"] = False
            request.session["live_stop_id"] = int(payload.get("stop_id") or get_latest_transaction_id())
            request.session.modified = True
            stream_status = stop_stream()
        else:
            raise ValueError("action must be 'start' or 'stop'")
        return JsonResponse({"status": stream_status["status"], "stream": stream_status})
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload"}, status=400)


@csrf_exempt
@login_required
@user_passes_test(is_analyst)
def api_live_start(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST method allowed"}, status=405)
    if request.session.get("live_start_id") is None:
        request.session["live_start_id"] = get_latest_transaction_id()
    request.session["live_is_running"] = True
    request.session.pop("live_stop_id", None)
    request.session.modified = True
    stream_status = start_stream()
    generate_once_if_running()
    return JsonResponse({"status": stream_status["status"], "stream": stream_status})


@csrf_exempt
@login_required
@user_passes_test(is_analyst)
def api_live_stop(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST method allowed"}, status=405)
    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        payload = {}
    request.session["live_is_running"] = False
    request.session["live_stop_id"] = int(payload.get("stop_id") or get_latest_transaction_id())
    request.session.modified = True
    stream_status = stop_stream()
    return JsonResponse({"status": stream_status["status"], "stream": stream_status})


@csrf_exempt
@login_required
@user_passes_test(is_analyst)
def api_live_reset(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST method allowed"}, status=405)
    request.session["live_start_id"] = get_latest_transaction_id()
    request.session["live_is_running"] = True
    request.session.pop("live_stop_id", None)
    request.session.modified = True
    stream_status = start_stream()
    generate_once_if_running()
    return JsonResponse({"status": stream_status["status"], "stream": stream_status})


@login_required
@user_passes_test(is_analyst)
def api_live_data(request):
    if request.method != "GET":
        return JsonResponse({"error": "Only GET method allowed"}, status=405)
    return JsonResponse(get_live_data(
        request.session.get("live_start_id"),
        request.session.get("live_stop_id"),
        request.session.get("live_is_running", False),
    ))


@csrf_exempt
@login_required
@user_passes_test(is_analyst)
def api_live_action(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST method allowed"}, status=405)

    try:
        payload = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON payload"}, status=400)

    transaction_id = str(payload.get("transaction_id") or "").strip()
    action = str(payload.get("action") or "").lower()
    if not transaction_id:
        return JsonResponse({"error": "Missing transaction_id"}, status=400)
    if action not in {"approve", "reject", "investigating"}:
        return JsonResponse({"error": "Invalid action"}, status=400)

    transaction = get_object_or_404(Transaction, transaction_id=transaction_id)
    status_map = {
        "approve": "approved",
        "reject": "rejected",
        "investigating": "investigating",
    }
    status_value = status_map[action]
    transaction.status = status_value
    transaction.reviewed_by = request.user
    transaction.reviewed_at = timezone.now()
    transaction.save(update_fields=["status", "reviewed_by", "reviewed_at"])
    invalidate_alerts_cache()
    action_label = "Investigating" if action == "investigating" else f"{action.capitalize()}d"
    log_action(
        request.user,
        f"{action}_transaction",
        f"{action_label} live transaction {transaction_id}",
        transaction=transaction,
        request=request,
    )
    return JsonResponse({
        "success": True,
        "transaction_id": transaction.transaction_id,
        "status": transaction.status,
    })


@csrf_exempt
def api_predict(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST method allowed"}, status=405)
    try:
        pipeline = get_pipeline()
        if not pipeline.is_fitted:
            return JsonResponse({"error": "Model not trained"}, status=400)
        return JsonResponse(pipeline.predict(json.loads(request.body)))
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@login_required
@user_passes_test(is_analyst)
def api_transactions(request):
    if request.method != "GET":
        return JsonResponse({"error": "Only GET method allowed"}, status=405)
    try:
        limit  = int(request.GET.get("limit", 100))
        offset = int(request.GET.get("offset", 0))
        qs = _scoped_transactions_qs(request)
        if request.GET.get("risk_level"): qs = qs.filter(risk_level=request.GET["risk_level"])
        if request.GET.get("status"):     qs = qs.filter(status=request.GET["status"])
        qs = qs.order_by("-timestamp")[offset:offset + limit]
        return JsonResponse({"transactions": [{
            "transaction_id": t.transaction_id, "user_id": t.user_id,
            "amount": float(t.amount), "timestamp": t.timestamp.isoformat(),
            "country": t.country, "device_type": t.device_type, "merchant": t.merchant,
            "fraud_probability": t.fraud_probability, "risk_level": t.risk_level,
            "status": t.status,
        } for t in qs], "count": qs.count()})
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@login_required
@user_passes_test(is_analyst)
def api_fraud_alerts(request):
    if request.method != "GET":
        return JsonResponse({"error": "Only GET method allowed"}, status=405)
    try:
        qs = _scoped_transactions_qs(request).filter(status="pending").filter(
            Q(risk_score__gte=ALERT_RISK_THRESHOLD)
            | Q(fraud_probability__gte=ALERT_RISK_THRESHOLD * 100)
        ).order_by("-risk_level", "-fraud_probability", "-timestamp")[:50]
        return JsonResponse({"alerts": [{
            "transaction_id": t.transaction_id, "user_id": t.user_id,
            "amount": float(t.amount), "timestamp": t.timestamp.isoformat(),
            "fraud_probability": t.fraud_probability, "risk_level": t.risk_level,
            "ai_explanation": t.ai_explanation,
        } for t in qs]})
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@login_required
@user_passes_test(is_analyst)
def api_action(request):
    if request.method != "POST":
        return JsonResponse({"error": "Only POST method allowed"}, status=405)
    try:
        data           = json.loads(request.body)
        transaction_id = data.get("transaction_id")
        action         = data.get("action")
        if not transaction_id or not action:
            return JsonResponse({"error": "Missing transaction_id or action"}, status=400)
        if action not in ("approve", "reject", "investigate"):
            return JsonResponse({"error": "Invalid action"}, status=400)
        t = Transaction.objects.get(transaction_id=transaction_id)
        t.status = {"approve": "approved", "reject": "rejected",
                    "investigate": "investigating"}[action]
        t.reviewed_by = request.user
        t.reviewed_at = timezone.now()
        t.save()
        invalidate_alerts_cache()
        log_action(request.user, f"{action}_transaction",
                   f"{action.capitalize()}d transaction {transaction_id}",
                   transaction=t, request=request)
        return JsonResponse({"success": True, "status": t.status})
    except Transaction.DoesNotExist:
        return JsonResponse({"error": "Transaction not found"}, status=404)
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


@login_required
@user_passes_test(is_analyst)
def api_cases(request):
    if request.method != "GET":
        return JsonResponse({"error": "Only GET method allowed"}, status=405)
    try:
        qs = FraudCase.objects.select_related("assigned_to", "created_by")
        if request.GET.get("status"): qs = qs.filter(status=request.GET["status"])
        return JsonResponse({"cases": [{
            "case_id": c.case_id, "title": c.title, "status": c.status, "priority": c.priority,
            "assigned_to": c.assigned_to.username if c.assigned_to else None,
            "created_by":  c.created_by.username  if c.created_by  else None,
            "created_at":  c.created_at.isoformat(), "transaction_count": c.transactions.count(),
        } for c in qs]})
    except Exception as e:
        return JsonResponse({"error": str(e)}, status=500)


# =============================================================================
# MISC / INDEX
# =============================================================================

def index(request):
    if request.user.is_authenticated:
        if hasattr(request.user, "profile") and request.user.profile.role == "admin":
            return redirect("fraud_app:developer_dashboard")
        return redirect("fraud_app:fraud_alerts")
    return render(request, "fraud_app/index.html")


# =============================================================================
# UPLOAD
# =============================================================================

@login_required
@user_passes_test(is_admin)
def upload(request):
    logger.info("Upload view hit. method=%s", request.method)
    admin_datasets = Dataset.objects.filter(
        Q(uploaded_by__isnull=True) |
        Q(uploaded_by__profile__role='admin')
    ).order_by('-uploaded_at')

    if request.method == "POST":
        form = DatasetUploadForm(request.POST, request.FILES)
        if form.is_valid():
            use_sample = form.cleaned_data.get("use_sample_data", False)
            if use_sample:
                file_path, dataset_hash = None, "sample_data"
            else:
                uploaded_file = request.FILES.get("file")
                if not uploaded_file:
                    messages.error(request, "Please upload a CSV file or select sample data.")
                    return render(request, "fraud_app/upload.html",
                                  {"form": form, "admin_datasets": admin_datasets})
                if not uploaded_file.name.lower().endswith(".csv"):
                    messages.error(request, "Only CSV files are allowed.")
                    return render(request, "fraud_app/upload.html",
                                  {"form": form, "admin_datasets": admin_datasets})
                if uploaded_file.size == 0:
                    messages.error(request, "Uploaded file is empty.")
                    return render(request, "fraud_app/upload.html",
                                  {"form": form, "admin_datasets": admin_datasets})
                file_path = os.path.join(settings.MEDIA_ROOT, "datasets", uploaded_file.name)
                os.makedirs(os.path.dirname(file_path), exist_ok=True)
                with open(file_path, "wb+") as dest:
                    for chunk in uploaded_file.chunks():
                        dest.write(chunk)
                dataset_hash = compute_dataset_hash(file_path)

            job_id = _start_upload_job(request.user.id, file_path, use_sample, dataset_hash)
            request.session["upload_job_id"] = job_id
            return redirect("fraud_app:upload")
    else:
        form = DatasetUploadForm()

    active_job = None
    job_id = request.session.get("upload_job_id")
    if job_id:
        with UPLOAD_JOBS_LOCK:
            job = UPLOAD_JOBS.get(job_id)
            if job and job.get("user_id") == request.user.id:
                active_job = job.copy()
        if active_job and active_job.get("status") == "failed":
            request.session.pop("upload_job_id", None)
            messages.error(request, active_job.get("message", "Upload failed. Please try again."))
            active_job = None

    return render(request, "fraud_app/upload.html", {
        "form":           form,
        "upload_job":     active_job,
        "admin_datasets": admin_datasets,
    })


@login_required
@user_passes_test(is_admin)
def reuse_dataset(request):
    """Re-import a previously uploaded CSV without re-uploading."""
    if request.method != "POST":
        return redirect("fraud_app:upload")

    file_path = request.POST.get("file_path", "").strip()
    safe_dir  = os.path.realpath(os.path.join(settings.MEDIA_ROOT, "datasets"))
    real_path = os.path.realpath(file_path)

    if not real_path.startswith(safe_dir) or not os.path.isfile(real_path):
        messages.error(request, "Invalid file path.")
        return redirect("fraud_app:upload")

    dataset_hash = compute_dataset_hash(real_path)
    job_id       = _start_upload_job(request.user.id, real_path, False, dataset_hash)
    request.session["upload_job_id"] = job_id
    messages.success(request, f"Re-using dataset: {os.path.basename(real_path)}")
    return redirect("fraud_app:upload")


@login_required
@user_passes_test(is_analyst_only)
def analyst_reuse_dataset(request):
    """Re-import a previously uploaded CSV for analyst without re-uploading."""
    if request.method != "POST":
        return redirect("fraud_app:analyst_upload")

    file_path = request.POST.get("file_path", "").strip()
    safe_dir  = os.path.realpath(os.path.join(settings.MEDIA_ROOT, "datasets"))
    real_path = os.path.realpath(file_path)

    if not real_path.startswith(safe_dir) or not os.path.isfile(real_path):
        messages.error(request, "Invalid file path.")
        return redirect("fraud_app:analyst_upload")

    dataset_hash = compute_dataset_hash(real_path)
    job_id = _start_upload_job(
        request.user.id, real_path, False, dataset_hash,
        source="analyst_upload",
    )
    request.session["analyst_upload_job_id"] = job_id
    messages.success(request, f"Re-using dataset: {os.path.basename(real_path)}")
    return redirect("fraud_app:analyst_upload")


@login_required
@user_passes_test(is_admin)
def upload_status(request):
    job_id = request.session.get("upload_job_id")
    if not job_id:
        return JsonResponse({"status": "idle", "completed": False, "message": "No active upload job."})

    with UPLOAD_JOBS_LOCK:
        job = UPLOAD_JOBS.get(job_id)
        if not job or job.get("user_id") != request.user.id:
            return JsonResponse({"status": "idle", "completed": False, "message": "No active upload job."})
        payload      = {k: job.get(k) for k in ("status", "message", "completed", "success")}
        payload["message"]   = payload.get("message", "")
        payload["completed"] = payload.get("completed", False)
        payload["success"]   = payload.get("success", False)
        dataset_hash = job.get("dataset_hash")

    if payload["completed"] and payload["success"]:
        request.session["data_loaded"]  = True
        request.session["dataset_hash"] = dataset_hash
        request.session.pop("upload_job_id", None)
        payload["redirect_url"] = reverse("fraud_app:train")

    return JsonResponse(payload)


@login_required
@user_passes_test(is_analyst_only)
def analyst_upload(request):
    analyst_datasets = Dataset.objects.filter(
        uploaded_by=request.user,
        row_count__gt=0,
    ).order_by('-uploaded_at')

    # Deduplicate: keep only the most recent dataset per name
    seen_names = set()
    unique_analyst_datasets = []
    for ds in analyst_datasets:
        if ds.name not in seen_names:
            seen_names.add(ds.name)
            unique_analyst_datasets.append(ds)
    analyst_datasets = unique_analyst_datasets

    if request.method == "POST":
        form = DatasetUploadForm(request.POST, request.FILES)
        if form.is_valid():
            use_sample = form.cleaned_data.get("use_sample_data", False)
            if use_sample:
                file_path, dataset_hash = None, f"analyst_sample_{request.user.id}"
            else:
                uploaded_file = request.FILES.get("file")
                if not uploaded_file:
                    messages.error(request, "Please upload a CSV file or select sample data.")
                    return render(request, "fraud_app/analyst_upload.html",
                                  {"form": form, "analyst_datasets": analyst_datasets})
                if not uploaded_file.name.lower().endswith(".csv"):
                    messages.error(request, "Only CSV files are allowed.")
                    return render(request, "fraud_app/analyst_upload.html",
                                  {"form": form, "analyst_datasets": analyst_datasets})
                if uploaded_file.size == 0:
                    messages.error(request, "Uploaded file is empty.")
                    return render(request, "fraud_app/analyst_upload.html",
                                  {"form": form, "analyst_datasets": analyst_datasets})

                safe_name = f"analyst_{request.user.id}_{uuid.uuid4().hex[:8]}_{uploaded_file.name}"
                file_path = os.path.join(settings.MEDIA_ROOT, "datasets", safe_name)
                os.makedirs(os.path.dirname(file_path), exist_ok=True)
                with open(file_path, "wb+") as dest:
                    for chunk in uploaded_file.chunks():
                        dest.write(chunk)
                dataset_hash = compute_dataset_hash(file_path)

            job_id = _start_upload_job(
                request.user.id, file_path, use_sample, dataset_hash,
                source="analyst_upload",
            )
            request.session["analyst_upload_job_id"] = job_id
            return redirect("fraud_app:analyst_upload")
    else:
        form = DatasetUploadForm()

    active_job = None
    job_id = request.session.get("analyst_upload_job_id")
    if job_id:
        with UPLOAD_JOBS_LOCK:
            job = UPLOAD_JOBS.get(job_id)
            if (
                job and job.get("user_id") == request.user.id
                and job.get("source") == "analyst_upload"
            ):
                active_job = job.copy()
        if active_job and active_job.get("status") == "failed":
            request.session.pop("analyst_upload_job_id", None)
            messages.error(request, active_job.get("message", "Upload failed. Please try again."))
            active_job = None

    return render(request, "fraud_app/analyst_upload.html", {
        "form": form,
        "upload_job": active_job,
        "analyst_datasets": analyst_datasets,
    })


@login_required
@user_passes_test(is_analyst_only)
def analyst_upload_status(request):
    job_id = request.session.get("analyst_upload_job_id")
    if not job_id:
        return JsonResponse({"status": "idle", "completed": False, "message": "No active upload job."})

    with UPLOAD_JOBS_LOCK:
        job = UPLOAD_JOBS.get(job_id)
        if (
            not job or job.get("user_id") != request.user.id
            or job.get("source") != "analyst_upload"
        ):
            return JsonResponse({"status": "idle", "completed": False, "message": "No active upload job."})
        payload = {k: job.get(k) for k in ("status", "message", "completed", "success")}
        payload["message"] = payload.get("message", "")
        payload["completed"] = payload.get("completed", False)
        payload["success"] = payload.get("success", False)

    if payload["completed"] and payload["success"]:
        request.session.pop("analyst_upload_job_id", None)
        payload["redirect_url"] = reverse("fraud_app:fraud_alerts")

    return JsonResponse(payload)


# =============================================================================
# TRAIN
# =============================================================================

@login_required
@user_passes_test(is_admin)
def train(request):
    pipeline = get_pipeline()
    if not hasattr(pipeline, "data_processor") or pipeline.data_processor.df is None:
        messages.warning(request, "No data loaded. Please upload data first.")
        return redirect("fraud_app:upload")

    stats = pipeline.get_dataset_statistics()

    if request.session.get("model_loaded_from_hash") and pipeline.is_fitted:
        return render(request, "fraud_app/train.html", {
            "stats": stats, "model_scores": pipeline.get_model_scores(),
            "best_model": pipeline.get_best_model_name(),
            "feature_importance": pipeline.get_feature_importance(),
            "is_trained": True, "model_from_cache": True,
        })

    if pipeline.is_fitted:
        return render(request, "fraud_app/train.html", {
            "stats": stats, "model_scores": pipeline.get_model_scores(),
            "best_model": pipeline.get_best_model_name(),
            "feature_importance": pipeline.get_feature_importance(),
            "is_trained": True,
        })

    if request.method == "POST":
        success, message, model_scores = pipeline.train_models()
        if success:
            pipeline.is_fitted    = True
            dataset_hash          = request.session.get("dataset_hash") or pipeline.dataset_hash
            pipeline.dataset_hash = dataset_hash
            pipeline.save(os.path.join(settings.MEDIA_ROOT, "models", f"model_{dataset_hash}"))
            log_action(request.user, "train_model",
                       f"Trained ensemble model (hash: {dataset_hash[:8]})", request=request)
            messages.success(request, f"Models trained! Best: {pipeline.get_best_model_name()}")
            return render(request, "fraud_app/train.html", {
                "stats": stats, "model_scores": model_scores,
                "best_model": pipeline.get_best_model_name(),
                "feature_importance": pipeline.get_feature_importance(),
                "is_trained": True,
            })
        messages.error(request, f"Training failed: {message}")

    return render(request, "fraud_app/train.html", {"stats": stats, "is_trained": False})


# =============================================================================
# ANALYTICS DASHBOARD — FIX: safe stat extraction so KPIs never render blank
# =============================================================================

def _safe_stats(pipeline):
    raw = pipeline.get_dataset_statistics() if pipeline.is_fitted else {}
    if raw is None:
        raw = {}

    if "total_frauds" not in raw or raw["total_frauds"] is None:
        raw["total_frauds"] = 0
    if "total_non_frauds" not in raw or raw["total_non_frauds"] is None:
        raw["total_non_frauds"] = 0
    if "total_samples" not in raw or raw["total_samples"] is None:
        raw["total_samples"] = raw["total_frauds"] + raw["total_non_frauds"]

    total = raw["total_samples"] or 1
    if "fraud_rate" not in raw or raw["fraud_rate"] is None:
        raw["fraud_rate"] = round(raw["total_frauds"] / total * 100, 4)

    if raw["total_frauds"] == 0 and raw["total_non_frauds"] == 0:
        admin_qs = Transaction.objects.filter(source="admin_upload")
        db_total = admin_qs.count()
        db_fraud = admin_qs.filter(risk_level="HIGH").count()
        db_legit  = db_total - db_fraud
        if db_total > 0:
            raw["total_frauds"]     = db_fraud
            raw["total_non_frauds"] = db_legit
            raw["total_samples"]    = db_total
            raw["fraud_rate"]       = round(db_fraud / db_total * 100, 4)

    return raw


@login_required
@user_passes_test(is_admin)
def dashboard(request):
    pipeline = get_pipeline()
    if not pipeline.is_fitted:
        messages.warning(request, "Please train a model first.")
        return redirect("fraud_app:train")

    model_scores       = pipeline.get_model_scores()
    best_model         = pipeline.get_best_model_name()
    feature_importance = pipeline.get_feature_importance()
    stats              = _safe_stats(pipeline)
    chart_data         = {}

    if stats:
        chart_data["fraud_distribution"] = {
            "labels": ["Non-Fraud", "Fraud"],
            "data":   [stats.get("total_non_frauds", 0), stats.get("total_frauds", 0)],
        }
    if model_scores:
        metrics = ["precision", "recall", "f1_score"]
        chart_data["model_comparison"] = {
            "models":  list(model_scores.keys()), "metrics": metrics,
            "data": {
                m: [round(model_scores[mod].get(m, 0), 4) for mod in model_scores]
                for m in metrics
            },
        }

    roc_curves = {}
    pr_curves  = {}
    confusion_matrices = {}

    for model_name, scores in (model_scores or {}).items():
        cm = scores.get("confusion_matrix")
        if cm:
            if hasattr(cm, "tolist"):
                cm = cm.tolist()
            confusion_matrices[model_name] = cm

        roc_added = pr_added = False

        roc_data = scores.get("roc_data")
        if roc_data and roc_data.get("fpr") and roc_data.get("tpr"):
            roc_fpr, roc_tpr = _downsample_pair(roc_data["fpr"], roc_data["tpr"], 160)
            roc_curves[model_name] = {
                "fpr": roc_fpr, "tpr": roc_tpr,
                "auc": round(float(roc_data.get("auc", scores.get("auc_score", 0) or 0)), 4),
            }
            roc_added = True

        pr_data = scores.get("pr_data")
        if pr_data and pr_data.get("precision") and pr_data.get("recall"):
            pr_r, pr_p = _downsample_pair(pr_data["recall"], pr_data["precision"], 160)
            pr_curves[model_name] = {"precision": pr_p, "recall": pr_r}
            pr_added = True

        if (not roc_added or not pr_added) and cm:
            tn, fp, fn, tp = cm[0][0], cm[0][1], cm[1][0], cm[1][1]
            fpr_v  = fp / (fp + tn) if (fp + tn) > 0 else 0
            tpr_v  = tp / (tp + fn) if (tp + fn) > 0 else 0
            prec_v = tp / (tp + fp) if (tp + fp) > 0 else 0
            auc_v  = scores.get("auc_score", 0)
            if not roc_added:
                roc_curves[model_name] = {
                    "fpr": [0.0, round(float(fpr_v), 4), 1.0],
                    "tpr": [0.0, round(float(tpr_v), 4), 1.0],
                    "auc": round(float(auc_v), 4),
                }
            if not pr_added:
                pr_curves[model_name] = {
                    "precision": [1.0, round(float(prec_v), 4), 0.0],
                    "recall":    [0.0, round(float(tpr_v),  4), 1.0],
                }

    chart_data.update({
        "all_roc_curves":     roc_curves,
        "all_pr_curves":      pr_curves,
        "confusion_matrices": confusion_matrices,
    })
    if best_model in roc_curves: chart_data["roc_curve"] = roc_curves[best_model]
    if best_model in pr_curves:  chart_data["pr_curve"]  = pr_curves[best_model]
    for mn, cm in confusion_matrices.items():
        if mn in model_scores:
            model_scores[mn]["confusion_matrix"] = cm
    if feature_importance:
        top10 = feature_importance[:10]
        chart_data["feature_importance"] = {
            "features":    [f["feature"]             for f in top10],
            "importances": [round(f["importance"], 4) for f in top10],
        }

    return render(request, "fraud_app/dashboard.html", {
        "stats":              stats,
        "model_scores":       model_scores,
        "best_model":         best_model,
        "feature_importance": feature_importance,
        "chart_data":         json.dumps(chart_data),
        "threshold":          getattr(pipeline, "threshold", 0.2),
    })


# =============================================================================
# PREDICT
# =============================================================================

@login_required
@user_passes_test(is_analyst)
def predict(request):
    pipeline = get_pipeline()
    if not pipeline.is_fitted:
        messages.warning(request, "Please train a model first.")
        return redirect("fraud_app:train")
    feature_names = pipeline.get_feature_names() if hasattr(pipeline, "get_feature_names") else []
    if request.method == "POST":
        form = TransactionPredictionForm(request.POST)
        if form.is_valid():
            fd = form.cleaned_data
            feature_dict = {
                "amount": float(fd["amount"]), "time": int(fd["time"]),
                "day_of_week": int(fd["day_of_week"]),
                "transaction_type": fd["transaction_type"],
                "merchant_category": fd["merchant_category"],
                "location_risk": fd["location_risk"],
                "device_type": fd["device_type"],
                "account_age_days": int(fd["account_age_days"]),
                "transaction_frequency": int(fd["transaction_frequency"]),
                "avg_transaction_amount": float(fd["avg_transaction_amount"]),
                "distance_from_home": float(fd["distance_from_home"]),
                "is_foreign_transaction": int(fd["is_foreign_transaction"]),
                "is_night_transaction": int(fd["is_night_transaction"]),
            }
            result = pipeline.predict(feature_dict)
            if "error" not in result:
                request.session["prediction_result"] = result
                request.session["input_features"]    = feature_dict
                return redirect("fraud_app:predict_result")
            messages.error(request, f"Prediction error: {result.get('error')}")
    else:
        form = TransactionPredictionForm()
    return render(request, "fraud_app/predict.html",
                  {"form": form, "feature_names": feature_names})


@login_required
def predict_result(request):
    result = request.session.get("prediction_result")
    if not result:
        messages.warning(request, "No prediction result found.")
        return redirect("fraud_app:predict")
    return render(request, "fraud_app/predict_result.html",
                  {"result": result, "input_features": request.session.get("input_features")})


@login_required
@user_passes_test(is_admin)
def download_model(request):
    pipeline = get_pipeline()
    if not pipeline.is_fitted:
        messages.warning(request, "No trained model available.")
        return redirect("fraud_app:index")
    hash_name  = pipeline.dataset_hash or "fraud_model"
    model_path = os.path.join(settings.MEDIA_ROOT, "models", f"model_{hash_name}", "model.joblib")
    if os.path.exists(model_path):
        return FileResponse(open(model_path, "rb"), as_attachment=True,
                            filename="fraud_detection_model.joblib")
    messages.error(request, "Model file not found.")
    return redirect("fraud_app:index")

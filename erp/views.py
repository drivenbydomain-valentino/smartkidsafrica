import csv
import io
from decimal import Decimal
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.crypto import get_random_string
from .forms import SchoolStudentImportForm
from .models import AssessmentRecord, SmartCoinWallet, award_smartcoins
from datetime import timedelta
from django.utils import timezone

User = get_user_model()
FINANCE_PLANS = {
    "starter_pro": {
        "code": "starter_pro",
        "name": "Business & Finance Pro (Monthly)",
        "amount_ngn": Decimal("3500.00"),
        "days": 30,
    },
    "founder_term": {
        "code": "founder_term",
        "name": "Business & Finance Term Pass (90 Days)",
        "amount_ngn": Decimal("8500.00"),
        "days": 90,
    },
}


def _has_active_paid_subscription(request):
    if not request.session.session_key:
        request.session.create()

    expires_ts = request.session.get("erp_finance_sub_expires_ts")
    if expires_ts is not None:
        if timezone.now().timestamp() <= float(expires_ts):
            return True
        request.session.pop("erp_finance_sub_expires_ts", None)
        request.session["has_paid_subscription"] = False
        request.session["erp_paid_subscription"] = False

    return bool(request.session.get("has_paid_subscription")) or bool(
        request.session.get("erp_paid_subscription")
    )


def subscribe_finance_class(request):
    """Login-free Naira subscription activation for advanced business & finance classes."""
    if not request.session.session_key:
        request.session.create()

    selected_plan_key = (
        request.POST.get("plan_code") or request.GET.get("plan") or "starter_pro"
    ).strip()
    if selected_plan_key not in FINANCE_PLANS:
        selected_plan_key = "starter_pro"

    if request.method == "POST":
        plan = FINANCE_PLANS[selected_plan_key]
        confirm_payment = request.POST.get("confirm_payment", "yes").strip().lower()
        if confirm_payment not in {"yes", "true", "1", "on"}:
            messages.warning(request, "Confirm payment activation to unlock advanced classes.")
            return redirect("erp:subscribe_finance_class")

        expires_at = timezone.now() + timedelta(days=plan["days"])
        request.session["has_paid_subscription"] = True
        request.session["erp_paid_subscription"] = True
        request.session["erp_finance_plan_code"] = plan["code"]
        request.session["erp_finance_plan_name"] = plan["name"]
        request.session["erp_finance_amount_ngn"] = str(plan["amount_ngn"])
        request.session["erp_finance_sub_expires_ts"] = expires_at.timestamp()
        request.session.modified = True

        messages.success(
            request,
            f"Activated {plan['name']} (₦{plan['amount_ngn']:,.0f}) for {plan['days']} days. "
            "Advanced business profit, cashflow, and break-even classes are now unlocked.",
        )
        return redirect("erp:financial_simulators")

    return render(
        request,
        "erp/finance_subscribe.html",
        {
            "plans": FINANCE_PLANS.values(),
            "selected_plan_code": selected_plan_key,
            "is_subscribed": _has_active_paid_subscription(request),
            "active_plan_name": request.session.get("erp_finance_plan_name", ""),
            "guest_mode": not request.user.is_authenticated,
        },
    )


def _has_active_paid_subscription(request):
    if not request.session.session_key:
        request.session.create()
    return bool(request.session.get("has_paid_subscription")) or bool(
        request.session.get("erp_paid_subscription")
    )


@login_required
def bulk_import_students(request):
    """
    CSV columns:
    username,email,first_name,last_name,parent_username,initial_coins
    """
    summary = None

    if request.method == "POST":
        form = SchoolStudentImportForm(request.POST, request.FILES)
        if form.is_valid():
            csv_file = form.cleaned_data["csv_file"]
            school_name = form.cleaned_data["school_name"].strip()

            decoded = csv_file.read().decode("utf-8-sig", errors="replace")
            reader = csv.DictReader(io.StringIO(decoded))

            created_count = 0
            updated_count = 0
            row_errors = []

            for idx, row in enumerate(reader, start=2):
                username = (row.get("username") or "").strip()
                if not username:
                    row_errors.append(f"Row {idx}: missing username.")
                    continue

                email = (row.get("email") or "").strip()
                first_name = (row.get("first_name") or "").strip()
                last_name = (row.get("last_name") or "").strip()
                parent_username = (row.get("parent_username") or "").strip()

                try:
                    initial_coins = int((row.get("initial_coins") or "0").strip() or 0)
                except ValueError:
                    initial_coins = 0

                user, created = User.objects.get_or_create(
                    username=username,
                    defaults={
                        "email": email,
                        "first_name": first_name,
                        "last_name": last_name,
                    },
                )
                if created:
                    user.set_password(get_random_string(10))
                    user.save()
                    created_count += 1
                else:
                    if email:
                        user.email = email
                    if first_name:
                        user.first_name = first_name
                    if last_name:
                        user.last_name = last_name
                    user.save()
                    updated_count += 1

                SmartCoinWallet.objects.get_or_create(user=user)
                if initial_coins > 0:
                    award_smartcoins(user, initial_coins, "School onboarding welcome bonus")

                parent_user = (
                    User.objects.filter(username=parent_username).first()
                    if parent_username
                    else None
                )
                if parent_user or school_name:
                    qs = AssessmentRecord.objects.filter(student=user)
                    if parent_user:
                        qs.filter(parent__isnull=True).update(parent=parent_user)
                    if school_name:
                        qs.filter(school_name="").update(school_name=school_name)

            summary = {
                "created": created_count,
                "updated": updated_count,
                "errors": row_errors,
            }
            messages.success(
                request,
                f"Imported students: {created_count} created, {updated_count} updated.",
            )
            return redirect("erp:bulk_import_students")
    else:
        form = SchoolStudentImportForm()

    return render(
        request,
        "erp/school_bulk_import.html",
        {"form": form, "summary": summary},
    )


@login_required
def parent_report_card(request):
    records = AssessmentRecord.objects.filter(parent=request.user).select_related("student")
    if not records.exists():
        records = AssessmentRecord.objects.filter(student=request.user).select_related("student")

    term_filter = request.GET.get("term", "").strip()
    if term_filter:
        records = records.filter(term=term_filter)

    record_list = list(records)
    grand_total = sum((r.total_score for r in record_list), Decimal("0.00"))
    average_score = (
        (grand_total / Decimal(len(record_list))).quantize(Decimal("0.1"))
        if record_list
        else Decimal("0.0")
    )

    wallet, _ = SmartCoinWallet.objects.get_or_create(user=request.user)
    recent_txs = wallet.transactions.all()[:10]

    return render(
        request,
        "erp/parent_report_card.html",
        {
            "records": record_list,
            "average_score": average_score,
            "wallet": wallet,
            "recent_txs": recent_txs,
            "selected_term": term_filter,
        },
    )


def financial_simulators(request):
    """Offline-capable Alpine.js financial literacy simulators (free starter + paid advanced)."""
    wallet = (
        SmartCoinWallet.objects.filter(user=request.user).first()
        if request.user.is_authenticated
        else None
    )
    is_subscribed = _has_active_paid_subscription(request)
    return render(
        request,
        "erp/financial_simulators.html",
        {
            "wallet": wallet,
            "is_subscribed": is_subscribed,
            "can_access_advanced": is_subscribed,
            "guest_mode": not request.user.is_authenticated,
        },
    )


def smarttech_sandbox(request):
    """Browser-based SmartTech logic & code sandbox with zero extra server RAM."""
    wallet = (
        SmartCoinWallet.objects.filter(user=request.user).first()
        if request.user.is_authenticated
        else None
    )
    is_subscribed = _has_active_paid_subscription(request)
    return render(
        request,
        "erp/smarttech_sandbox.html",
        {
            "wallet": wallet,
            "is_subscribed": is_subscribed,
            "can_access_advanced": is_subscribed,
            "guest_mode": not request.user.is_authenticated,
        },
    )

def reset_finance_subscription(request):
    """Clear session finance subscription flags so guest gating can be tested."""
    if not request.session.session_key:
        request.session.create()

    for key in (
        "has_paid_subscription",
        "erp_paid_subscription",
        "erp_finance_plan_code",
        "erp_finance_plan_name",
        "erp_finance_amount_ngn",
        "erp_finance_sub_expires_ts",
    ):
        request.session.pop(key, None)

    request.session["has_paid_subscription"] = False
    request.session["erp_paid_subscription"] = False
    request.session.modified = True

    messages.info(
        request,
        "Finance session subscription cleared. Free starter labs remain open and advanced classes are locked.",
    )
    return redirect("erp:subscribe_finance_class")
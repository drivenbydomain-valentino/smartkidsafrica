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

User = get_user_model()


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

@login_required
def financial_simulators(request):
    """Offline-capable Alpine.js financial literacy simulators (Budget, Compound Interest, Mini-Startup)."""
    wallet, _ = SmartCoinWallet.objects.get_or_create(user=request.user)
    return render(
        request,
        "erp/financial_simulators.html",
        {"wallet": wallet},
    )


@login_required
def smarttech_sandbox(request):
    """Browser-based SmartTech logic & code sandbox with zero extra server RAM."""
    wallet, _ = SmartCoinWallet.objects.get_or_create(user=request.user)
    return render(
        request,
        "erp/smarttech_sandbox.html",
        {"wallet": wallet},
    )
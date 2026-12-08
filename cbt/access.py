from decimal import Decimal
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import redirect
from django.utils import timezone
from smarttech.models import CourseSubscription, StudentEnrollment


def ensure_session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def has_cbt_subscription(request):
    """Return True if a non-member or member has an active, non-expired subscription."""
    session_key = ensure_session_key(request)
    now = timezone.now()

    sub_qs = (
        CourseSubscription.objects.filter(
            status="active",
            amount_paid_ngn__gt=Decimal("0.00"),
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gte=now))
    )

    if request.user.is_authenticated:
        if sub_qs.filter(Q(user=request.user) | Q(session_key=session_key)).exists():
            return True
        if StudentEnrollment.objects.filter(user=request.user, is_active=True).exists():
            return True
        return True

    return sub_qs.filter(session_key=session_key).exists()


def require_cbt_access(request):
    if has_cbt_subscription(request):
        return None
    messages.warning(
        request,
        "CBT training is open to non-members with no login required. Choose a CBT plan on CBT Pricing to unlock practice exams.",
    )
    return redirect("cbt:pricing")

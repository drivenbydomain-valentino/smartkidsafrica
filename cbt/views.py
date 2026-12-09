from urllib.parse import urlencode

from django.contrib import messages
from django.db.models import Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .cbt_services import (
    PlaceholderPaymentGateway,
    filter_subjects_for_stream,
    generate_attempt_study_plan,
    seed_exam_catalog,
)
from .models import (
    CBTExamSubscription,
    CBTPaymentRecord,
    COUNTRY_CHOICES,
    EXAM_CHOICES,
    ExamAttempt,
    ExamCategoryPlan,
    ExamPaper,
    ExamSubject,
    STREAM_CHOICES,
)


def _ensure_cbt_session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def _get_or_create_cbt_subscription(request):
    """Retrieve or create a CBTExamSubscription for authenticated users or guest sessions."""
    session_key = _ensure_cbt_session_key(request)
    if request.user.is_authenticated:
        sub = CBTExamSubscription.objects.filter(user=request.user).first()
        if not sub:
            sub = CBTExamSubscription.objects.filter(session_key=session_key).first()
            if sub:
                sub.user = request.user
                sub.save(update_fields=["user"])
        if not sub:
            sub = CBTExamSubscription.objects.create(
                user=request.user,
                session_key=session_key,
                stream="science",
                is_active=False,
            )
        return sub

    sub = CBTExamSubscription.objects.filter(session_key=session_key).first()
    if not sub:
        sub = CBTExamSubscription.objects.create(
            user=None,
            session_key=session_key,
            stream="science",
            is_active=False,
        )
    return sub


def _attempt_owner_filter(request):
    session_key = _ensure_cbt_session_key(request)
    if request.user.is_authenticated:
        return Q(user=request.user) | Q(session_key=session_key)
    return Q(session_key=session_key)


def _payment_owner_filter(request):
    session_key = _ensure_cbt_session_key(request)
    if request.user.is_authenticated:
        return Q(user=request.user) | Q(session_key=session_key)
    return Q(session_key=session_key)


def _build_question_rows(questions, saved_answers):
    rows = []
    for q in questions:
        qid_str = str(q.id)
        chosen = (saved_answers or {}).get(qid_str, "")
        options = [
            ("A", q.option_a),
            ("B", q.option_b),
            ("C", q.option_c),
            ("D", q.option_d),
        ]
        rows.append(
            {
                "question": q,
                "chosen_option": chosen,
                "is_correct": bool(chosen and chosen == q.correct_option),
                "options": options,
            }
        )
    return rows


def cbt_dashboard_view(request):
    seed_exam_catalog()

    sub = _get_or_create_cbt_subscription(request)
    owner_attempts_q = _attempt_owner_filter(request)
    owner_payments_q = _payment_owner_filter(request)

    selected_stream = request.GET.get("stream") or sub.stream or "science"
    if selected_stream not in dict(STREAM_CHOICES):
        selected_stream = "science"

    active_bodies = sub.active_exam_bodies()
    subj_map = sub.active_subject_map()

    plans = list(
        ExamCategoryPlan.objects.filter(is_active=True).prefetch_related(
            Prefetch(
                "subjects",
                queryset=filter_subjects_for_stream(
                    ExamSubject.objects.filter(is_active=True),
                    selected_stream,
                ),
                to_attr="stream_subjects",
            )
        )
    )

    for plan in plans:
        plan.is_subscribed = plan.exam_body in active_bodies
        allowed_names = subj_map.get(plan.exam_body, set())
        for subj in plan.stream_subjects:
            subj.is_active_subj = plan.is_subscribed and (
                subj.name.strip().lower() in allowed_names
            )

    requested_body = request.GET.get("exam_body", "").strip().upper()
    active_plan = next((p for p in plans if p.exam_body == requested_body), None)
    if not active_plan and plans:
        active_plan = next((p for p in plans if p.is_subscribed), plans[0])

    dropdown_subjects = active_plan.stream_subjects if active_plan else []
    selected_subj_id = request.GET.get("subject_id", "")
    current_subject = next(
        (s for s in dropdown_subjects if str(s.id) == str(selected_subj_id)),
        next(
            (s for s in dropdown_subjects if s.is_active_subj),
            dropdown_subjects[0] if dropdown_subjects else None,
        ),
    )

    matching_papers = ExamPaper.objects.filter(is_published=True)
    if active_plan:
        matching_papers = matching_papers.filter(exam_body=active_plan.exam_body)
    if current_subject:
        matching_papers = matching_papers.filter(subject__iexact=current_subject.name)

    can_practice_current = bool(
        active_plan
        and active_plan.is_subscribed
        and current_subject
        and current_subject.is_active_subj
    )

    recent_attempts = (
        ExamAttempt.objects.filter(owner_attempts_q).select_related("paper")[:5]
    )
    recent_payments = CBTPaymentRecord.objects.filter(owner_payments_q)[:5]

    return render(
        request,
        "cbt/cbt_dashboard.html",
        {
            "subscription": sub,
            "selected_stream": selected_stream,
            "stream_choices": STREAM_CHOICES,
            "country_choices": COUNTRY_CHOICES,
            "exam_choices": EXAM_CHOICES,
            "plans": plans,
            "active_plan": active_plan,
            "dropdown_subjects": dropdown_subjects,
            "current_subject": current_subject,
            "can_practice_current": can_practice_current,
            "matching_papers": matching_papers,
            "recent_attempts": recent_attempts,
            "recent_payments": recent_payments,
            "channel_name": PlaceholderPaymentGateway.channel_name,
        },
    )


def cbt_subscribe_view(request):
    seed_exam_catalog()

    sub = _get_or_create_cbt_subscription(request)
    session_key = _ensure_cbt_session_key(request)
    active_user = request.user if request.user.is_authenticated else None

    if request.method == "POST":
        stream = request.POST.get("stream", "science")
        if stream not in dict(STREAM_CHOICES):
            stream = "science"

        plan_ids = [int(x) for x in request.POST.getlist("plan_ids") if x.isdigit()]
        subject_ids = [int(x) for x in request.POST.getlist("subject_ids") if x.isdigit()]

        selected_plans = list(
            ExamCategoryPlan.objects.filter(id__in=plan_ids, is_active=True)
        )
        if not selected_plans:
            messages.error(
                request,
                "Select at least one exam category (e.g., WAEC, NECO, GCE, JAMB) to subscribe.",
            )
            return redirect("cbt:cbt_subscribe")

        selected_subjects = list(
            filter_subjects_for_stream(
                ExamSubject.objects.filter(
                    id__in=subject_ids,
                    exam_category__in=selected_plans,
                    is_active=True,
                ),
                stream,
            )
        )

        payment, updated_sub = PlaceholderPaymentGateway.process_subscription(
            user=active_user,
            stream=stream,
            plans=selected_plans,
            subjects=selected_subjects,
        )
        if session_key:
            if not updated_sub.session_key:
                updated_sub.session_key = session_key
                updated_sub.save(update_fields=["session_key"])
            if payment and not payment.session_key:
                payment.session_key = session_key
                payment.save(update_fields=["session_key"])

        bodies_str = ", ".join(p.exam_body for p in selected_plans)
        messages.success(
            request,
            f"Activated {bodies_str} ({updated_sub.get_stream_display()}) via {PlaceholderPaymentGateway.channel_name}. "
            f"Ref: {payment.reference} — ₦{payment.amount_ngn:,.2f}. Unselected exams and subjects remain inactive.",
        )

        primary_plan = selected_plans[0]
        first_matching_subj = next(
            (s for s in selected_subjects if s.exam_category_id == primary_plan.id),
            selected_subjects[0] if selected_subjects else None,
        )

        target_paper = None
        if first_matching_subj is not None:
            target_paper = (
                ExamPaper.objects.filter(
                    is_published=True,
                    exam_body=primary_plan.exam_body,
                    subject__iexact=first_matching_subj.name,
                )
                .order_by("id")
                .first()
            )

        if target_paper is None:
            subscribed_bodies = [p.exam_body for p in selected_plans]
            subscribed_subject_names = [s.name for s in selected_subjects]
            if subscribed_subject_names:
                for subj_name in subscribed_subject_names:
                    target_paper = (
                        ExamPaper.objects.filter(
                            is_published=True,
                            exam_body__in=subscribed_bodies,
                            subject__iexact=subj_name,
                        )
                        .order_by("id")
                        .first()
                    )
                    if target_paper is not None:
                        break
            else:
                target_paper = (
                    ExamPaper.objects.filter(
                        is_published=True,
                        exam_body__in=subscribed_bodies,
                    )
                    .order_by("id")
                    .first()
                )

        if target_paper is not None and updated_sub.can_access_paper(target_paper):
            return redirect("cbt:cbt_paper_start", paper_id=target_paper.id)

        query_params = {
            "stream": stream,
            "exam_body": primary_plan.exam_body,
        }
        if len(selected_plans) > 1:
            query_params["exam_bodies"] = ",".join(p.exam_body for p in selected_plans)
        if first_matching_subj is not None:
            query_params["subject_id"] = first_matching_subj.id

        return redirect(f"{reverse('cbt:cbt_dashboard')}?{urlencode(query_params)}")

    current_stream = request.GET.get("stream") or sub.stream or "science"
    if current_stream not in dict(STREAM_CHOICES):
        current_stream = "science"

    plans = list(
        ExamCategoryPlan.objects.filter(is_active=True).prefetch_related(
            Prefetch(
                "subjects",
                queryset=filter_subjects_for_stream(
                    ExamSubject.objects.filter(is_active=True),
                    current_stream,
                ),
                to_attr="stream_subjects",
            )
        )
    )

    active_bodies = sub.active_exam_bodies()
    current_plan_ids = [p.id for p in plans if p.exam_body in active_bodies]
    current_subject_ids = list(sub.active_subjects.values_list("id", flat=True))

    return render(
        request,
        "cbt/cbt_subscribe.html",
        {
            "subscription": sub,
            "selected_stream": current_stream,
            "stream_choices": STREAM_CHOICES,
            "plans": plans,
            "current_plan_ids": current_plan_ids,
            "current_subject_ids": current_subject_ids,
            "channel_name": PlaceholderPaymentGateway.channel_name,
        },
    )


def cbt_paper_start_view(request, paper_id):
    paper = get_object_or_404(ExamPaper, id=paper_id, is_published=True)
    sub = _get_or_create_cbt_subscription(request)
    session_key = _ensure_cbt_session_key(request)
    active_user = request.user if request.user.is_authenticated else None
    owner_q = _attempt_owner_filter(request)

    if not sub.can_access_paper(paper):
        messages.warning(
            request,
            f"Access denied: {paper.exam_body} ({paper.subject}) is not active on your current subscription.",
        )
        return redirect("cbt:cbt_subscribe")

    questions = list(paper.questions.all())
    attempt = (
        ExamAttempt.objects.filter(owner_q, paper=paper)
        .order_by("-updated_at", "-id")
        .first()
    )

    wants_retake_get = (
        request.method == "GET"
        and request.GET.get("retake") == "1"
        and attempt
        and attempt.is_submitted
    )
    if wants_retake_get:
        attempt = ExamAttempt.objects.create(
            user=active_user,
            session_key=session_key,
            paper=paper,
            answers_json={},
            score=0,
            total_questions=len(questions),
            is_submitted=False,
            ai_study_plan="",
        )
        messages.info(request, f"Started a fresh attempt for {paper.title}.")
        return redirect("cbt:cbt_paper_start", paper_id=paper.id)

    if not attempt:
        attempt = ExamAttempt.objects.create(
            user=active_user,
            session_key=session_key,
            paper=paper,
            answers_json={},
            score=0,
            total_questions=len(questions),
            is_submitted=False,
        )

    if request.method == "POST":
        action = request.POST.get("action", "submit")

        if action == "retake":
            ExamAttempt.objects.create(
                user=active_user,
                session_key=session_key,
                paper=paper,
                answers_json={},
                score=0,
                total_questions=len(questions),
                is_submitted=False,
                ai_study_plan="",
            )
            messages.info(request, f"Started a new attempt for {paper.title}.")
            return redirect("cbt:cbt_paper_start", paper_id=paper.id)

        answers = dict(attempt.answers_json or {})

        for q in questions:
            field_name = f"question_{q.id}"
            if field_name in request.POST:
                val = request.POST.get(field_name, "").strip().upper()
                if val in {"A", "B", "C", "D"}:
                    answers[str(q.id)] = val

        attempt.answers_json = answers
        attempt.total_questions = len(questions)

        if action == "save" and not attempt.is_submitted:
            attempt.save()
            messages.info(request, "Progress saved. You can continue answering or submit when ready.")
            return redirect("cbt:cbt_paper_start", paper_id=paper.id)

        earned = 0
        for q in questions:
            if answers.get(str(q.id)) == q.correct_option:
                earned += 1

        attempt.score = earned
        attempt.is_submitted = True
        attempt.ai_study_plan = generate_attempt_study_plan(attempt, questions, answers)
        attempt.save()

        messages.success(
            request,
            f"Submitted {paper.title}: Score {attempt.score}/{attempt.total_questions}. Review explanations below.",
        )
        return redirect("cbt:cbt_paper_start", paper_id=paper.id)

    question_rows = _build_question_rows(questions, attempt.answers_json)
    percentage = (
        round((attempt.score / attempt.total_questions) * 100, 1)
        if attempt.is_submitted and attempt.total_questions > 0
        else None
    )
    previous_attempts = list(
        ExamAttempt.objects.filter(
            owner_q,
            paper=paper,
            is_submitted=True,
        ).order_by("-updated_at", "-id")[:10]
    )

    return render(
        request,
        "cbt/cbt_paper_runner.html",
        {
            "paper": paper,
            "attempt": attempt,
            "questions": questions,
            "question_rows": question_rows,
            "percentage": percentage,
            "previous_attempts": previous_attempts,
        },
    )

from django.http import JsonResponse
from django.views.decorators.http import require_GET


@require_GET
def exam_offline_pack(request, paper_id):
    paper = get_object_or_404(ExamPaper, id=paper_id, is_published=True)
    sub = _get_or_create_cbt_subscription(request)
    if not sub.can_access_paper(paper):
        return JsonResponse({"error": "Subscription required"}, status=403)

    owner_q = _attempt_owner_filter(request)
    attempt = (
        ExamAttempt.objects.filter(owner_q, paper=paper, is_submitted=False)
        .order_by("-updated_at", "-id")
        .first()
    )
    if not attempt:
        return JsonResponse({"error": "No active attempt"}, status=404)

    duration_minutes = getattr(paper, "duration_minutes", 30) or 30
    started_at = getattr(attempt, "created_at", None)
    if started_at:
        elapsed_seconds = max(0, int((timezone.now() - started_at).total_seconds()))
        remaining_seconds = max(0, duration_minutes * 60 - elapsed_seconds)
    else:
        remaining_seconds = duration_minutes * 60

    questions_payload = [
        {
            "id": q.id,
            "text": q.question_text,
            "options": [
                {"key": "A", "text": q.option_a},
                {"key": "B", "text": q.option_b},
                {"key": "C", "text": q.option_c},
                {"key": "D", "text": q.option_d},
            ],
        }
        for q in paper.questions.all()
    ]

    paper_url = reverse("cbt:cbt_paper_start", kwargs={"paper_id": paper.id})
    return JsonResponse(
        {
            "attempt_id": attempt.id,
            "paper_id": paper.id,
            "exam_title": paper.title,
            "duration_minutes": duration_minutes,
            "remaining_seconds": remaining_seconds,
            "save_url": paper_url,
            "submit_url": paper_url,
            "questions": questions_payload,
            "saved_answers": attempt.answers_json or {},
        }
    )
from decimal import Decimal
import uuid
from django.utils import timezone

from .models import (
    CBTExamSubscription,
    CBTPaymentRecord,
    ExamCategoryPlan,
    ExamSubject,
)

CURATED_EXAM_CATEGORIES = [
    {
        "exam_body": "JAMB",
        "title": "JAMB UTME (University Entrance)",
        "country_code": "NG",
        "default_syllabus": "JAMB-2026",
        "price_ngn": Decimal("2500.00"),
        "duration_days": 30,
        "sort_order": 1,
        "subjects": [
            ("Use of English", "general"),
            ("Mathematics", "general"),
            ("Physics", "science"),
            ("Chemistry", "science"),
            ("Biology", "science"),
            ("Literature in English", "arts"),
            ("Government", "arts"),
            ("CRS / IRS", "arts"),
            ("Economics", "commercial"),
            ("Commerce", "commercial"),
            ("Principles of Accounts", "commercial"),
        ],
    },
    {
        "exam_body": "WAEC",
        "title": "WAEC SSCE (West African O-Level)",
        "country_code": "NG",
        "default_syllabus": "WAEC-2026",
        "price_ngn": Decimal("3000.00"),
        "duration_days": 30,
        "sort_order": 2,
        "subjects": [
            ("Mathematics", "general"),
            ("English Language", "general"),
            ("Civic Education", "general"),
            ("Physics", "science"),
            ("Chemistry", "science"),
            ("Biology", "science"),
            ("Further Mathematics", "science"),
            ("Literature in English", "arts"),
            ("Government", "arts"),
            ("History", "arts"),
            ("Financial Accounting", "commercial"),
            ("Commerce", "commercial"),
            ("Economics", "commercial"),
        ],
    },
    {
        "exam_body": "NECO",
        "title": "NECO SSCE (National O-Level)",
        "country_code": "NG",
        "default_syllabus": "NECO-2026",
        "price_ngn": Decimal("2500.00"),
        "duration_days": 30,
        "sort_order": 3,
        "subjects": [
            ("Mathematics", "general"),
            ("English Language", "general"),
            ("Civic Education", "general"),
            ("Physics", "science"),
            ("Chemistry", "science"),
            ("Biology", "science"),
            ("Agricultural Science", "science"),
            ("Government", "arts"),
            ("Literature in English", "arts"),
            ("Economics", "commercial"),
            ("Commerce", "commercial"),
            ("Financial Accounting", "commercial"),
        ],
    },
    {
        "exam_body": "GCE",
        "title": "GCE Private / External O-Level",
        "country_code": "NG",
        "default_syllabus": "GCE-OLEVEL",
        "price_ngn": Decimal("2500.00"),
        "duration_days": 30,
        "sort_order": 4,
        "subjects": [
            ("Mathematics", "general"),
            ("English Language", "general"),
            ("Physics", "science"),
            ("Chemistry", "science"),
            ("Biology", "science"),
            ("Government", "arts"),
            ("Literature in English", "arts"),
            ("Economics", "commercial"),
            ("Commerce", "commercial"),
            ("Financial Accounting", "commercial"),
        ],
    },
    {
        "exam_body": "WASSCE",
        "title": "WASSCE (Ghana / West Africa O-Level)",
        "country_code": "GH",
        "default_syllabus": "WASSCE-GH",
        "price_ngn": Decimal("3000.00"),
        "duration_days": 30,
        "sort_order": 5,
        "subjects": [
            ("Core Mathematics", "general"),
            ("English Language", "general"),
            ("Integrated Science", "science"),
            ("Elective Mathematics", "science"),
            ("Physics", "science"),
            ("Chemistry", "science"),
            ("Biology", "science"),
            ("Literature-in-English", "arts"),
            ("Government", "arts"),
            ("Economics", "commercial"),
            ("Financial Accounting", "commercial"),
            ("Cost Accounting", "commercial"),
        ],
    },
    {
        "exam_body": "BECE",
        "title": "BECE (Junior Secondary O-Level)",
        "country_code": "GH",
        "default_syllabus": "BECE-OLEVEL",
        "price_ngn": Decimal("1500.00"),
        "duration_days": 30,
        "sort_order": 6,
        "subjects": [
            ("Mathematics", "general"),
            ("English Language", "general"),
            ("Basic Science", "science"),
            ("Computing / ICT", "science"),
            ("Social Studies", "arts"),
            ("RME", "arts"),
            ("Career Technology", "commercial"),
        ],
    },
    {
        "exam_body": "KCSE",
        "title": "KCSE (Kenya Secondary O-Level)",
        "country_code": "KE",
        "default_syllabus": "KCSE-KE",
        "price_ngn": Decimal("2500.00"),
        "duration_days": 30,
        "sort_order": 7,
        "subjects": [
            ("Mathematics", "general"),
            ("English", "general"),
            ("Physics", "science"),
            ("Chemistry", "science"),
            ("Biology", "science"),
            ("History and Government", "arts"),
            ("CRE / IRE", "arts"),
            ("Business Studies", "commercial"),
        ],
    },
    {
        "exam_body": "MATRIC",
        "title": "National Senior Certificate (Matric)",
        "country_code": "ZA",
        "default_syllabus": "MATRIC-ZA",
        "price_ngn": Decimal("2500.00"),
        "duration_days": 30,
        "sort_order": 8,
        "subjects": [
            ("Mathematics", "general"),
            ("English Home Language", "general"),
            ("Physical Sciences", "science"),
            ("Life Sciences", "science"),
            ("History", "arts"),
            ("Geography", "arts"),
            ("Accounting", "commercial"),
            ("Business Studies", "commercial"),
            ("Economics", "commercial"),
        ],
    },
    {
        "exam_body": "MOCK",
        "title": "Pan-African Mock & Diagnostic Prep",
        "country_code": "PAN",
        "default_syllabus": "MOCK-GENERAL",
        "price_ngn": Decimal("1500.00"),
        "duration_days": 30,
        "sort_order": 9,
        "subjects": [
            ("Quantitative Reasoning", "general"),
            ("Verbal Reasoning", "general"),
            ("Applied Science", "science"),
            ("Humanities & Civics", "arts"),
            ("Commerce & Enterprise", "commercial"),
        ],
    },
]


def seed_exam_catalog():
    """Creates curated exam categories and subject subcategories idempotently."""
    for entry in CURATED_EXAM_CATEGORIES:
        plan, _ = ExamCategoryPlan.objects.get_or_create(
            exam_body=entry["exam_body"],
            defaults={
                "title": entry["title"],
                "country_code": entry["country_code"],
                "default_syllabus": entry["default_syllabus"],
                "price_ngn": entry["price_ngn"],
                "duration_days": entry["duration_days"],
                "sort_order": entry["sort_order"],
                "is_active": True,
            },
        )
        for idx, (subj_name, stream) in enumerate(entry["subjects"]):
            ExamSubject.objects.get_or_create(
                exam_category=plan,
                name=subj_name,
                defaults={
                    "stream": stream,
                    "sort_order": idx + 1,
                    "is_active": True,
                },
            )


def filter_subjects_for_stream(queryset, stream):
    """Includes subjects matching the selected stream plus general/compulsory subjects."""
    if stream in {"science", "arts", "commercial"}:
        return queryset.filter(stream__in=[stream, "general"])
    return queryset


class PlaceholderPaymentGateway:
    """
    Placeholder payment channel for Naira (₦) CBT subscriptions.
    Replace process_subscription with live gateway initialization/verification when ready.
    """

    channel_name = "Placeholder Payment Channel (Merchant Account Pending)"

    @staticmethod
    def compute_amount_ngn(plans):
        return sum((Decimal(p.price_ngn or 0) for p in plans), Decimal("0.00"))

    @classmethod
    def process_subscription(cls, user, stream, plans, subjects):
        total_ngn = cls.compute_amount_ngn(plans)
        ref = f"PAY-SIM-{uuid.uuid4().hex[:10].upper()}"

        payment = CBTPaymentRecord.objects.create(
            user=user,
            reference=ref,
            stream=stream,
            amount_ngn=total_ngn,
            channel_name=cls.channel_name,
            status="completed",
        )
        payment.exam_plans.set(plans)
        payment.subjects.set(subjects)

        sub, _ = CBTExamSubscription.objects.get_or_create(
            user=user,
            defaults={"stream": stream, "is_active": False},
        )
        sub.stream = stream
        plan_ids = [p.id for p in plans]
        valid_subjects = [s for s in subjects if s.exam_category_id in plan_ids]

        sub.subscribed_exams.set(plan_ids)
        sub.active_subjects.set([s.id for s in valid_subjects])
        sub.is_active = bool(plan_ids)
        sub.starts_at = timezone.now()
        max_days = max((p.duration_days for p in plans), default=30)
        sub.expires_at = timezone.now() + timezone.timedelta(days=max_days)
        sub.save()

        return payment, sub

from collections import Counter


def generate_attempt_study_plan(attempt, questions, answers):
    """Builds a topic-focused study plan using cbt.graph if available, with topic fallback."""
    missed_topics = []
    for q in questions:
        chosen = (answers or {}).get(str(q.id), "")
        if chosen != q.correct_option:
            missed_topics.append((q.topic or q.paper.subject or "General Concepts").strip())

    topic_counts = Counter(missed_topics)
    top_weak_topics = [t for t, _ in topic_counts.most_common(5)]

    try:
        from . import graph as cbt_graph  # type: ignore

        for fn_name in ("build_study_plan", "generate_study_plan", "run_diagnostic_graph", "invoke_graph"):
            fn = getattr(cbt_graph, fn_name, None)
            if callable(fn):
                result = fn(
                    user=attempt.user,
                    paper=attempt.paper,
                    score=attempt.score,
                    total_questions=attempt.total_questions,
                    missed_topics=top_weak_topics,
                    answers=answers,
                )
                if isinstance(result, str) and result.strip():
                    return result.strip()
                if isinstance(result, dict):
                    text = result.get("ai_study_plan") or result.get("study_plan") or result.get("summary")
                    if isinstance(text, str) and text.strip():
                        return text.strip()
    except Exception:
        pass

    if not top_weak_topics:
        return (
            f"Strong performance on {attempt.paper.exam_body} - {attempt.paper.subject}. "
            f"Maintain speed and accuracy with timed mixed past-question sets."
        )

    topics_formatted = ", ".join(top_weak_topics)
    return (
        f"Priority topics to review for {attempt.paper.exam_body} ({attempt.paper.subject}): {topics_formatted}. "
        f"Revise core rules on each topic, review missed question explanations, and retake a timed drill."
    )
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from cbt.models import ExamCategoryPlan, ExamPaper, ExamSubject, Question


EXAM_SPECS = [
    ("WAEC", "WAEC O-Level (SSCE)", "WAEC Syllabus", 5000),
    ("NECO", "NECO Senior School Certificate", "NECO Syllabus", 4500),
    ("GCE", "WAEC GCE (Private SSCE)", "WAEC GCE Syllabus", 5000),
    ("JAMB", "JAMB UTME", "JAMB UTME Syllabus", 6000),
]

STREAM_SUBJECTS = {
    "science": ["Mathematics", "English Language", "Physics", "Chemistry", "Biology"],
    "arts": ["English Language", "Mathematics", "Literature in English", "Government", "CRS"],
    "commercial": ["Mathematics", "English Language", "Economics", "Commerce", "Accounting"],
    "general": ["Mathematics", "English Language", "Civic Education", "Basic Science"],
}


def build_sample_questions(exam_body, subject, stream):
    return [
        {
            "order": 1,
            "topic": f"{subject} Core Concepts",
            "prompt": f"[{exam_body} - {stream.title()}] Which statement best describes a core principle of {subject}?",
            "option_a": "It ignores measurable evidence and definitions",
            "option_b": "It applies clear rules and structured problem-solving",
            "option_c": "It relies only on guesswork without method",
            "option_d": "It has no connection to exam syllabi",
            "correct_option": "B",
            "explanation": f"Structured reasoning and syllabus principles anchor {subject} questions in {exam_body}.",
        },
        {
            "order": 2,
            "topic": f"{subject} Applied Reasoning",
            "prompt": f"[{exam_body} - {subject}] A candidate practicing {subject} past questions improves accuracy fastest by:",
            "option_a": "Skipping explanations after wrong answers",
            "option_b": "Guessing every question without checking timing",
            "option_c": "Reviewing mistakes and timing each section",
            "option_d": "Memorizing option letters instead of concepts",
            "correct_option": "C",
            "explanation": "Tracking weak topics, timing attempts, and reading explanations builds reliable exam speed.",
        },
        {
            "order": 3,
            "topic": f"{subject} Exam Readiness",
            "prompt": f"[{exam_body}] Before submitting a {subject} CBT test paper, what should a candidate verify?",
            "option_a": "All intended questions have a selected option",
            "option_b": "The countdown timer has been ignored completely",
            "option_c": "Draft answers were deleted on purpose",
            "option_d": "The wrong exam body is selected",
            "correct_option": "A",
            "explanation": "Checking unanswered items before final submission prevents avoidable zero-score misses.",
        },
    ]


class Command(BaseCommand):
    help = "Seed or clear test plans, subjects, published papers, and sample questions for WAEC, NECO, GCE, and JAMB across streams."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-test-papers",
            action="store_true",
            help="Delete previously seeded [TEST] papers before recreating them.",
        )
        parser.add_argument(
            "--clear-test-data",
            action="store_true",
            help="Delete all [TEST] papers and their associated test questions and exit without seeding.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options["clear_test_data"]:
            test_papers_qs = ExamPaper.objects.filter(title__startswith="[TEST]")
            paper_ids = list(test_papers_qs.values_list("id", flat=True))
            questions_deleted, _ = Question.objects.filter(paper_id__in=paper_ids).delete()
            papers_deleted, _ = test_papers_qs.delete()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Cleared test data: {papers_deleted} test papers and {questions_deleted} related question records removed."
                )
            )
            return

        if options["reset_test_papers"]:
            ExamPaper.objects.filter(title__startswith="[TEST]").delete()

        papers_created = 0
        questions_created = 0

        for exam_body, plan_title, syllabus, price_ngn in EXAM_SPECS:
            plan, _ = ExamCategoryPlan.objects.get_or_create(
                exam_body=exam_body,
                defaults={
                    "title": plan_title,
                    "country_code": "NG",
                    "default_syllabus": syllabus,
                    "price_ngn": price_ngn,
                    "is_active": True,
                },
            )
            plan.title = plan_title
            plan.price_ngn = price_ngn
            plan.is_active = True
            plan.save()

            for stream, subjects in STREAM_SUBJECTS.items():
                for subj_name in subjects:
                    subj_slug = slugify(subj_name)
                    subj_obj, _ = ExamSubject.objects.get_or_create(
                        exam_category=plan,
                        slug=subj_slug,
                        defaults={
                            "name": subj_name,
                            "stream": stream,
                            "is_active": True,
                        },
                    )
                    if not subj_obj.is_active:
                        subj_obj.is_active = True
                        subj_obj.save(update_fields=["is_active"])

                    paper_title = f"[TEST] {exam_body} {subj_name} ({stream.title()}) Practice Set 1"
                    paper, created = ExamPaper.objects.get_or_create(
                        title=paper_title,
                        defaults={
                            "exam_body": exam_body,
                            "subject": subj_name,
                            "stream": stream,
                            "country_code": "NG",
                            "syllabus_tag": syllabus,
                            "duration_minutes": 45 if exam_body == "JAMB" else 60,
                            "is_published": True,
                        },
                    )
                    if created:
                        papers_created += 1
                    else:
                        paper.is_published = True
                        paper.save()

                    for q_data in build_sample_questions(exam_body, subj_name, stream):
                        _, q_created = Question.objects.get_or_create(
                            paper=paper,
                            order=q_data["order"],
                            defaults={
                                "topic": q_data["topic"],
                                "prompt": q_data["prompt"],
                                "option_a": q_data["option_a"],
                                "option_b": q_data["option_b"],
                                "option_c": q_data["option_c"],
                                "option_d": q_data["option_d"],
                                "correct_option": q_data["correct_option"],
                                "explanation": q_data["explanation"],
                            },
                        )
                        if q_created:
                            questions_created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"CBT test seed complete: {papers_created} new papers and {questions_created} new questions ready."
            )
        )

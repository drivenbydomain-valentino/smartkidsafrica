import csv
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from cbt.models import ExamCategoryPlan, ExamPaper, ExamSubject, Question


VALID_EXAM_BODIES = {"WAEC", "NECO", "GCE", "JAMB"}
VALID_STREAMS = {"science", "arts", "commercial", "general"}
VALID_OPTIONS = {"A", "B", "C", "D"}

DEFAULT_PLANS = {
    "WAEC": ("WAEC O-Level (SSCE)", "WAEC Syllabus", 5000),
    "NECO": ("NECO Senior School Certificate", "NECO Syllabus", 4500),
    "GCE": ("WAEC GCE (Private SSCE)", "WAEC GCE Syllabus", 5000),
    "JAMB": ("JAMB UTME", "JAMB UTME Syllabus", 6000),
}


def _parse_bool(raw_value, default=True):
    if raw_value is None or str(raw_value).strip() == "":
        return default
    return str(raw_value).strip().lower() in {"1", "true", "yes", "y", "published"}


def _parse_int(raw_value, default, field_name, row_num):
    if raw_value is None or str(raw_value).strip() == "":
        return default
    try:
        return int(float(str(raw_value).strip()))
    except ValueError as exc:
        raise CommandError(f"Row {row_num}: invalid integer for '{field_name}': {raw_value!r}") from exc


class Command(BaseCommand):
    help = "Import real WAEC, NECO, GCE, and JAMB past questions from a CSV file into ExamPaper and Question."

    def add_arguments(self, parser):
        parser.add_argument(
            "csv_path",
            type=str,
            help="Path to the UTF-8 CSV file containing past questions.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate the CSV and preview counts without writing changes to the database.",
        )
        parser.add_argument(
            "--unpublished",
            action="store_true",
            help="Force imported papers to is_published=False unless overridden or reviewed.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        csv_file = Path(options["csv_path"])
        if not csv_file.exists() or not csv_file.is_file():
            raise CommandError(f"CSV file not found: {csv_file}")

        dry_run = options["dry_run"]
        force_unpublished = options["unpublished"]

        papers_created = 0
        questions_created = 0
        questions_updated = 0
        rows_processed = 0

        with csv_file.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise CommandError("CSV file is missing a header row.")

            normalized_headers = {h.strip().lower(): h for h in reader.fieldnames if h}
            required_cols = [
                "exam_body",
                "subject",
                "prompt",
                "option_a",
                "option_b",
                "option_c",
                "option_d",
                "correct_option",
            ]
            for col in required_cols:
                if col not in normalized_headers:
                    raise CommandError(f"Missing required CSV column: '{col}'")

            if "order" not in normalized_headers and "question_number" not in normalized_headers:
                raise CommandError("CSV must include either an 'order' or 'question_number' column.")

            def get_val(row, *keys):
                for key in keys:
                    col_name = normalized_headers.get(key)
                    if col_name is not None and row.get(col_name) is not None:
                        val = str(row[col_name]).strip()
                        if val != "":
                            return val
                return ""

            for row_num, row in enumerate(reader, start=2):
                exam_body = get_val(row, "exam_body").upper()
                subject = get_val(row, "subject")
                prompt = get_val(row, "prompt")
                option_a = get_val(row, "option_a")
                option_b = get_val(row, "option_b")
                option_c = get_val(row, "option_c")
                option_d = get_val(row, "option_d")
                correct_option = get_val(row, "correct_option").upper()

                if not any([exam_body, subject, prompt, option_a, option_b, option_c, option_d]):
                    continue

                if exam_body not in VALID_EXAM_BODIES:
                    raise CommandError(
                        f"Row {row_num}: invalid exam_body {exam_body!r}. Expected one of {sorted(VALID_EXAM_BODIES)}."
                    )
                if not subject:
                    raise CommandError(f"Row {row_num}: 'subject' is required.")
                if not prompt:
                    raise CommandError(f"Row {row_num}: 'prompt' is required.")
                if not all([option_a, option_b, option_c, option_d]):
                    raise CommandError(f"Row {row_num}: all four options (option_a..option_d) are required.")
                if correct_option not in VALID_OPTIONS:
                    raise CommandError(
                        f"Row {row_num}: invalid correct_option {correct_option!r}. Expected A, B, C, or D."
                    )

                stream = get_val(row, "stream").lower() or "general"
                if stream not in VALID_STREAMS:
                    raise CommandError(
                        f"Row {row_num}: invalid stream {stream!r}. Expected one of {sorted(VALID_STREAMS)}."
                    )

                order = _parse_int(get_val(row, "order", "question_number"), None, "order", row_num)
                if order is None or order < 1:
                    raise CommandError(f"Row {row_num}: 'order' / 'question_number' must be a positive integer.")

                default_title, default_syllabus, default_price = DEFAULT_PLANS[exam_body]
                paper_title = (
                    get_val(row, "paper_title")
                    or f"{exam_body} {subject} ({stream.title()}) Past Questions"
                )
                country_code = (get_val(row, "country_code") or "NG").upper()[:2]
                syllabus_tag = get_val(row, "syllabus_tag") or default_syllabus
                default_duration = 45 if exam_body == "JAMB" else 60
                duration_minutes = _parse_int(
                    get_val(row, "duration_minutes"),
                    default_duration,
                    "duration_minutes",
                    row_num,
                )
                is_published = False if force_unpublished else _parse_bool(get_val(row, "is_published"), True)
                topic = get_val(row, "topic") or subject
                explanation = get_val(row, "explanation")

                rows_processed += 1

                if dry_run:
                    continue

                plan, _ = ExamCategoryPlan.objects.get_or_create(
                    exam_body=exam_body,
                    defaults={
                        "title": default_title,
                        "country_code": country_code,
                        "default_syllabus": default_syllabus,
                        "price_ngn": default_price,
                        "is_active": True,
                    },
                )

                subj_slug = slugify(subject)
                subj_obj, _ = ExamSubject.objects.get_or_create(
                    exam_category=plan,
                    slug=subj_slug,
                    defaults={
                        "name": subject,
                        "stream": stream,
                        "is_active": True,
                    },
                )
                if not subj_obj.is_active:
                    subj_obj.is_active = True
                    subj_obj.save(update_fields=["is_active"])

                paper, paper_created = ExamPaper.objects.get_or_create(
                    title=paper_title,
                    defaults={
                        "exam_body": exam_body,
                        "subject": subject,
                        "stream": stream,
                        "country_code": country_code,
                        "syllabus_tag": syllabus_tag,
                        "duration_minutes": duration_minutes,
                        "is_published": is_published,
                    },
                )
                if paper_created:
                    papers_created += 1
                else:
                    paper.exam_body = exam_body
                    paper.subject = subject
                    paper.stream = stream
                    paper.country_code = country_code
                    paper.syllabus_tag = syllabus_tag
                    paper.duration_minutes = duration_minutes
                    paper.is_published = is_published
                    paper.save()

                _, q_created = Question.objects.update_or_create(
                    paper=paper,
                    order=order,
                    defaults={
                        "topic": topic,
                        "prompt": prompt,
                        "option_a": option_a,
                        "option_b": option_b,
                        "option_c": option_c,
                        "option_d": option_d,
                        "correct_option": correct_option,
                        "explanation": explanation,
                    },
                )
                if q_created:
                    questions_created += 1
                else:
                    questions_updated += 1

        if dry_run:
            transaction.set_rollback(True)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Dry run complete: {rows_processed} valid question rows validated (no database changes made)."
                )
            )
            return

        self.stdout.write(
            self.style.SUCCESS(
                f"Import complete: {rows_processed} rows processed, {papers_created} new papers, "
                f"{questions_created} new questions, {questions_updated} updated questions."
            )
        )

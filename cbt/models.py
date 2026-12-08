from decimal import Decimal
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

COUNTRY_CHOICES = [
    ("NG", "Nigeria (JAMB / WAEC / NECO / GCE)"),
    ("GH", "Ghana (WASSCE / BECE)"),
    ("KE", "Kenya (KCSE)"),
    ("ZA", "South Africa (Matric)"),
    ("PAN", "Pan-African / General"),
]

EXAM_CHOICES = [
    ("JAMB", "JAMB"),
    ("WAEC", "WAEC"),
    ("NECO", "NECO"),
    ("GCE", "GCE"),
    ("WASSCE", "WASSCE"),
    ("BECE", "BECE"),
    ("KCSE", "KCSE"),
    ("MATRIC", "Matric"),
    ("MOCK", "Mock / General"),
]

STREAM_CHOICES = [
    ("science", "Science"),
    ("arts", "Arts"),
    ("commercial", "Commercial"),
    ("general", "General / All Streams"),
]


class ExamCategoryPlan(models.Model):
    """Curated exam category plan (e.g., WAEC, NECO, GCE, JAMB, WASSCE, BECE, KCSE)."""

    exam_body = models.CharField(max_length=12, choices=EXAM_CHOICES, unique=True)
    title = models.CharField(max_length=140)
    country_code = models.CharField(
        max_length=5,
        choices=COUNTRY_CHOICES,
        default="NG",
        db_index=True,
    )
    default_syllabus = models.CharField(max_length=50, blank=True, default="")
    price_ngn = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("2500.00"),
    )
    duration_days = models.PositiveIntegerField(default=30)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "exam_body"]

    def __str__(self):
        return f"{self.exam_body} ({self.country_code}) - ₦{self.price_ngn:,.0f}"


class ExamSubject(models.Model):
    """Subcategory subject scoped to an exam category and candidate stream."""

    exam_category = models.ForeignKey(
        ExamCategoryPlan,
        on_delete=models.CASCADE,
        related_name="subjects",
    )
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, blank=True)
    stream = models.CharField(max_length=20, choices=STREAM_CHOICES, default="general")
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["exam_category__sort_order", "sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["exam_category", "slug"],
                name="unique_cbt_exam_subject_slug",
            )
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)[:115] or "subject"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.exam_category.exam_body} - {self.name} [{self.stream}]"


class ExamPaper(models.Model):
    title = models.CharField(max_length=150)  # e.g., "JAMB Use of English & Math Mock 1"
    country_code = models.CharField(
        max_length=5,
        choices=COUNTRY_CHOICES,
        default="NG",
        db_index=True,
    )
    syllabus_tag = models.CharField(
        max_length=50,
        blank=True,
        default="",
        help_text="e.g. JAMB-2026, WASSCE-GH, KCSE",
    )
    exam_body = models.CharField(max_length=12, choices=EXAM_CHOICES, default="JAMB")
    stream = models.CharField(max_length=20, choices=STREAM_CHOICES, default="general")
    subject = models.CharField(max_length=80)
    duration_minutes = models.PositiveIntegerField(default=60)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.country_code}] {self.exam_body} - {self.title}"


class Question(models.Model):
    paper = models.ForeignKey(ExamPaper, on_delete=models.CASCADE, related_name="questions")
    order = models.PositiveIntegerField(default=1)
    topic = models.CharField(max_length=100, blank=True)  # e.g., "Quadratic Equations"
    prompt = models.TextField()
    option_a = models.CharField(max_length=500)
    option_b = models.CharField(max_length=500)
    option_c = models.CharField(max_length=500)
    option_d = models.CharField(max_length=500)
    correct_option = models.CharField(
        max_length=1, choices=[("A", "A"), ("B", "B"), ("C", "C"), ("D", "D")]
    )
    explanation = models.TextField(blank=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"Q{self.order}: {self.prompt[:60]}"


class CBTExamSubscription(models.Model):
    """Subscriber's active exam bodies, academic stream, and selected subjects."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="cbt_exam_subscriptions",
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    stream = models.CharField(max_length=20, choices=STREAM_CHOICES, default="science")
    subscribed_exams = models.ManyToManyField(
        ExamCategoryPlan,
        blank=True,
        related_name="active_subscribers",
    )
    active_subjects = models.ManyToManyField(
        ExamSubject,
        blank=True,
        related_name="active_users",
    )
    is_active = models.BooleanField(default=False)
    starts_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_valid(self):
        if not self.is_active:
            return False
        if self.expires_at and timezone.now() > self.expires_at:
            return False
        return True

    def active_exam_bodies(self):
        if not self.is_valid:
            return set()
        return set(
            self.subscribed_exams.filter(is_active=True).values_list("exam_body", flat=True)
        )

    def active_subject_map(self):
        """Returns {exam_body: set_of_subject_names_lowercase} for subscribed exams only."""
        allowed_bodies = self.active_exam_bodies()
        mapping = {body: set() for body in allowed_bodies}
        if not allowed_bodies:
            return mapping
        for subj in self.active_subjects.filter(
            is_active=True,
            exam_category__exam_body__in=allowed_bodies,
        ).select_related("exam_category"):
            mapping[subj.exam_category.exam_body].add(subj.name.strip().lower())
        return mapping

    def can_access_paper(self, paper):
        bodies = self.active_exam_bodies()
        if paper.exam_body not in bodies:
            return False
        subj_map = self.active_subject_map()
        allowed_names = subj_map.get(paper.exam_body, set())
        if not allowed_names:
            return False
        return (paper.subject or "").strip().lower() in allowed_names

    def __str__(self):
        owner = self.user or self.session_key or "Guest"
        return f"{owner} ({self.stream}) - Active: {self.is_valid}"


class CBTPaymentRecord(models.Model):
    """Payment channel ledger (placeholder until payment merchant account is ready)."""

    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("completed", "Completed (Placeholder / Sandbox)"),
        ("failed", "Failed"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="cbt_payment_records",
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    reference = models.CharField(max_length=64, unique=True)
    stream = models.CharField(max_length=20, choices=STREAM_CHOICES, default="science")
    exam_plans = models.ManyToManyField(ExamCategoryPlan, blank=True)
    subjects = models.ManyToManyField(ExamSubject, blank=True)
    amount_ngn = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    channel_name = models.CharField(
        max_length=80,
        default="Placeholder Channel (Account Pending)",
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.reference} - ₦{self.amount_ngn:,.2f} ({self.status})"


class ExamAttempt(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    paper = models.ForeignKey(ExamPaper, on_delete=models.CASCADE)
    answers_json = models.JSONField(default=dict)  # {"question_id": "A"}
    score = models.PositiveIntegerField(default=0)
    total_questions = models.PositiveIntegerField(default=0)
    is_submitted = models.BooleanField(default=False)
    ai_study_plan = models.TextField(blank=True)  # Cached LangGraph diagnostic
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        owner = self.user or self.session_key or "Guest"
        return f"{owner} - {self.paper} ({self.score}/{self.total_questions})"
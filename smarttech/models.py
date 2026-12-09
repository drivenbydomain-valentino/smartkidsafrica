from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone


class CourseTrack(models.Model):
    LANGUAGE_CHOICES = [
        ("javascript", "JavaScript"),
        ("python", "Python"),
        ("html_css", "HTML & CSS"),
        ("sql", "SQL"),
    ]

    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=120)
    language = models.CharField(max_length=24, choices=LANGUAGE_CHOICES, default="javascript")
    level_tag = models.CharField(max_length=40, default="Beginner")
    summary = models.TextField()
    price_ngn = models.PositiveIntegerField(default=0)
    school_price_ngn = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["sort_order", "title"]

    @property
    def language_label(self):
        return self.get_language_display()

    def __str__(self):
        return f"{self.title} ({self.get_language_display()})"


class CodingLesson(models.Model):
    track = models.ForeignKey(CourseTrack, on_delete=models.CASCADE, related_name="lessons")
    order = models.PositiveIntegerField(default=1)
    title = models.CharField(max_length=150)
    prompt = models.TextField()
    starter_code = models.TextField(blank=True)
    expected_output_contains = models.CharField(max_length=255, blank=True)
    is_free_preview = models.BooleanField(default=False)

    class Meta:
        ordering = ["track", "order"]
        unique_together = [("track", "order")]

    def __str__(self):
        return f"{self.track.title} - {self.order}. {self.title}"


class StudentEnrollment(models.Model):
    PLAN_CHOICES = [
        ("free_preview", "Free Preview"),
        ("school_license", "School License"),
        ("student_pro", "Student Pro"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="smarttech_enrollments",
    )
    track = models.ForeignKey(
        CourseTrack,
        on_delete=models.CASCADE,
        related_name="enrollments",
    )
    plan_type = models.CharField(max_length=24, choices=PLAN_CHOICES, default="free_preview")
    is_active = models.BooleanField(default=True)
    enrolled_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("user", "track")]

    def __str__(self):
        return f"{self.user} -> {self.track} ({self.plan_type})"


from django.conf import settings
from django.db import models


class CodeSubmission(models.Model):
    lesson = models.ForeignKey(
        CodingLesson,
        on_delete=models.CASCADE,
        related_name="submissions",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="smarttech_submissions",
    )
    session_key = models.CharField(
        max_length=64,
        blank=True,
        default="",
        db_index=True,
    )
    submitted_code = models.TextField(blank=True, default="")
    output_log = models.TextField(blank=True, default="")
    passed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["lesson", "user"]),
            models.Index(fields=["lesson", "session_key"]),
        ]

    def __str__(self):
        owner = self.user.username if self.user else f"guest:{self.session_key[:8]}"
        return f"{self.lesson} ({owner})"


class SubscriptionPlan(models.Model):
    PLAN_KIND_CHOICES = [
        ("student_monthly", "Student Monthly"),
        ("student_term", "Student Term Pass"),
        ("school_bundle", "School Lab License"),
    ]

    code = models.SlugField(unique=True, max_length=60)
    name = models.CharField(max_length=120)
    plan_kind = models.CharField(max_length=30, choices=PLAN_KIND_CHOICES, default="student_monthly")
    track = models.ForeignKey(
        CourseTrack,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="subscription_plans",
        help_text="Leave blank to unlock all SmartTech tracks",
    )
    price_ngn = models.DecimalField(max_digits=10, decimal_places=2)
    duration_days = models.PositiveIntegerField(default=30)
    seat_limit = models.PositiveIntegerField(default=1)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["price_ngn"]

    def __str__(self):
        return f"{self.name} (₦{self.price_ngn})"


class CourseSubscription(models.Model):
    STATUS_CHOICES = [
        ("active", "Active"),
        ("pending", "Pending Payment"),
        ("expired", "Expired"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="smarttech_subscriptions",
    )
    session_key = models.CharField(max_length=64, blank=True, db_index=True)
    subscriber_name = models.CharField(max_length=120, blank=True)
    subscriber_email = models.EmailField(blank=True)
    plan = models.ForeignKey(
        SubscriptionPlan,
        on_delete=models.PROTECT,
        related_name="subscriptions",
    )
    track = models.ForeignKey(
        CourseTrack,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="subscriptions",
    )
    amount_paid_ngn = models.DecimalField(max_digits=10, decimal_places=2)
    payment_reference = models.CharField(max_length=80, unique=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="pending")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.expires_at and self.plan_id:
            base_time = self.created_at or timezone.now()
            self.expires_at = base_time + timedelta(days=self.plan.duration_days)
        super().save(*args, **kwargs)

    @property
    def is_currently_active(self):
        if self.status != "active" or self.amount_paid_ngn <= 0:
            return False
        if self.expires_at and timezone.now() > self.expires_at:
            return False
        return True

    def __str__(self):
        return f"{self.payment_reference} - {self.plan.name} ({self.status})"

# class SmartTechSubmission(models.Model):
#     lesson = models.ForeignKey(
#         SmartTechLesson,
#         on_delete=models.CASCADE,
#         related_name="submissions",
#     )
#     user = models.ForeignKey(
#         settings.AUTH_USER_MODEL,
#         on_delete=models.CASCADE,
#         null=True,
#         blank=True,
#         related_name="smarttech_submissions",
#     )
#     session_key = models.CharField(
#         max_length=64,
#         blank=True,
#         default="",
#         db_index=True,
#     )
#     code = models.TextField()
#     output_log = models.TextField(blank=True, default="")
#     passed = models.BooleanField(default=False)
#     updated_at = models.DateTimeField(auto_now=True)

#     class Meta:
#         indexes = [
#             models.Index(fields=["lesson", "user"]),
#             models.Index(fields=["lesson", "session_key"]),
#         ]
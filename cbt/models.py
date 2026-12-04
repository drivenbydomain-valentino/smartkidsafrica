# cbt/models.py
from django.conf import settings
from django.db import models


class ExamPaper(models.Model):
    EXAM_CHOICES = [("JAMB", "JAMB"), ("WAEC", "WAEC"), ("NECO", "NECO")]
    title = models.CharField(max_length=150)  # e.g., "JAMB Use of English & Math Mock 1"
    exam_body = models.CharField(max_length=10, choices=EXAM_CHOICES, default="JAMB")
    subject = models.CharField(max_length=80)
    duration_minutes = models.PositiveIntegerField(default=60)
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.exam_body} - {self.title}"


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


class ExamAttempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    paper = models.ForeignKey(ExamPaper, on_delete=models.CASCADE)
    answers_json = models.JSONField(default=dict)  # {"question_id": "A"}
    score = models.PositiveIntegerField(default=0)
    total_questions = models.PositiveIntegerField(default=0)
    is_submitted = models.BooleanField(default=False)
    ai_study_plan = models.TextField(blank=True)  # Cached LangGraph diagnostic
    updated_at = models.DateTimeField(auto_now=True)
from django.contrib import admin
from .models import ExamAttempt, ExamPaper, Question


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 1
    fields = ("order", "topic", "prompt", "option_a", "option_b", "option_c", "option_d", "correct_option")


@admin.register(ExamPaper)
class ExamPaperAdmin(admin.ModelAdmin):
    list_display = ("title", "exam_body", "subject", "duration_minutes", "is_published", "created_at")
    list_filter = ("exam_body", "is_published", "subject")
    search_fields = ("title", "subject")
    inlines = [QuestionInline]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("order", "paper", "topic", "correct_option")
    list_filter = ("paper__exam_body", "paper", "topic")
    search_fields = ("prompt", "topic")


@admin.register(ExamAttempt)
class ExamAttemptAdmin(admin.ModelAdmin):
    list_display = ("user", "paper", "score", "total_questions", "is_submitted", "updated_at")
    list_filter = ("is_submitted", "paper__exam_body")
    search_fields = ("user__username", "user__email", "paper__title")
    readonly_fields = ("updated_at",)
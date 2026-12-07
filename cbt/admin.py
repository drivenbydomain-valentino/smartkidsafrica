from django.contrib import admin
from .models import (
    CBTExamSubscription,
    CBTPaymentRecord,
    ExamAttempt,
    ExamCategoryPlan,
    ExamPaper,
    ExamSubject,
    Question,
)


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 1


@admin.register(ExamCategoryPlan)
class ExamCategoryPlanAdmin(admin.ModelAdmin):
    list_display = (
        "exam_body",
        "title",
        "country_code",
        "default_syllabus",
        "price_ngn",
        "duration_days",
        "is_active",
        "sort_order",
    )
    list_filter = ("country_code", "is_active")
    search_fields = ("exam_body", "title", "default_syllabus")
    list_editable = ("price_ngn", "is_active", "sort_order")


@admin.register(ExamSubject)
class ExamSubjectAdmin(admin.ModelAdmin):
    list_display = ("name", "exam_category", "stream", "is_active", "sort_order")
    list_filter = ("exam_category", "stream", "is_active")
    search_fields = ("name", "exam_category__exam_body")
    list_editable = ("is_active", "sort_order")


@admin.register(ExamPaper)
class ExamPaperAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "exam_body",
        "stream",
        "country_code",
        "syllabus_tag",
        "subject",
        "duration_minutes",
        "is_published",
    )
    list_filter = ("exam_body", "stream", "country_code", "is_published")
    search_fields = ("title", "subject", "syllabus_tag")
    inlines = [QuestionInline]


@admin.register(CBTExamSubscription)
class CBTExamSubscriptionAdmin(admin.ModelAdmin):
    list_display = ("user", "stream", "is_active", "expires_at", "updated_at")
    list_filter = ("stream", "is_active")
    search_fields = ("user__username", "user__email")
    filter_horizontal = ("subscribed_exams", "active_subjects")


@admin.register(CBTPaymentRecord)
class CBTPaymentRecordAdmin(admin.ModelAdmin):
    list_display = ("reference", "user", "amount_ngn", "channel_name", "status", "created_at")
    list_filter = ("status", "stream")
    search_fields = ("reference", "user__username")


@admin.register(ExamAttempt)
class ExamAttemptAdmin(admin.ModelAdmin):
    list_display = ("user", "paper", "score", "total_questions", "is_submitted", "updated_at")
    list_filter = ("is_submitted", "paper__exam_body")
    search_fields = ("user__username", "paper__title")
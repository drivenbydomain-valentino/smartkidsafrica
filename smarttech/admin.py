from django.contrib import admin
from .models import CodeSubmission, CodingLesson, CourseTrack, StudentEnrollment


@admin.register(CourseTrack)
class CourseTrackAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "language", "level_tag", "price_ngn", "is_active", "sort_order")
    list_filter = ("language", "is_active")
    prepopulated_fields = {"slug": ("title",)}
    search_fields = ("title", "summary")


@admin.register(CodingLesson)
class CodingLessonAdmin(admin.ModelAdmin):
    list_display = ("title", "track", "order", "is_free_preview")
    list_filter = ("track", "is_free_preview")
    ordering = ("track", "order")


@admin.register(StudentEnrollment)
class StudentEnrollmentAdmin(admin.ModelAdmin):
    list_display = ("user", "track", "plan_type", "is_active", "enrolled_at")
    list_filter = ("plan_type", "is_active", "track")
    search_fields = ("user__username", "user__email")


@admin.register(CodeSubmission)
class CodeSubmissionAdmin(admin.ModelAdmin):
    list_display = ("user", "lesson", "passed", "updated_at")
    list_filter = ("passed",)

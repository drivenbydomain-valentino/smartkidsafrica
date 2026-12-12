from django.contrib import admin
from . models import Post, StudentProfile, AdminProfile, SchoolProfile, ParentProfile, TeacherProfile
from django.contrib import admin
from .models import SmartTubeVideo

from django.contrib import admin
from .models import SmartTubeVideo


from django.contrib import admin
from .models import SmartTubeVideo


@admin.register(SmartTubeVideo)
class SmartTubeVideoAdmin(admin.ModelAdmin):
    list_display = ("title", "track", "age_group", "duration", "is_active", "sort_order")
    list_filter = ("track", "age_group", "is_active")
    search_fields = ("title", "slug", "track")
    prepopulated_fields = {"slug": ("title",)}
    list_editable = ("is_active", "sort_order")
    fieldsets = (
        (
            "Episode Details",
            {
                "fields": ("title", "slug", "track", "age_group", "duration", "is_active", "sort_order"),
            },
        ),
        (
            "Video Source",
            {
                "fields": ("video_file", "video_url", "embed_url"),
            },
        ),
        (
            "Poster Artwork",
            {
                "fields": ("poster_image", "poster_url"),
            },
        ),
    )
# Register your models here.
admin.site.register(Post)
admin.site.register(StudentProfile)
admin.site.register(AdminProfile)
admin.site.register(SchoolProfile)
admin.site.register(TeacherProfile)
admin.site.register(ParentProfile)

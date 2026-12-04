from django.contrib import admin
from .models import AssessmentRecord, SmartCoinTransaction, SmartCoinWallet


@admin.register(AssessmentRecord)
class AssessmentRecordAdmin(admin.ModelAdmin):
    list_display = ("student", "subject", "term", "session_label", "ca1_score", "ca2_score", "exam_score", "total_score", "grade_letter")
    list_filter = ("term", "session_label", "school_name")
    search_fields = ("student__username", "subject")


@admin.register(SmartCoinWallet)
class SmartCoinWalletAdmin(admin.ModelAdmin):
    list_display = ("user", "balance", "updated_at")
    search_fields = ("user__username",)


@admin.register(SmartCoinTransaction)
class SmartCoinTransactionAdmin(admin.ModelAdmin):
    list_display = ("wallet", "tx_type", "amount", "reason", "created_at")
    list_filter = ("tx_type",)
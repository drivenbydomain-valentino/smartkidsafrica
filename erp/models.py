from decimal import Decimal
from django.conf import settings
from django.db import models, transaction


class SmartCoinWallet(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="erp_smartcoin_wallet",
    )
    balance = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user} - {self.balance} SmartCoins"


class SmartCoinTransaction(models.Model):
    TX_EARN = "EARN"
    TX_SPEND = "SPEND"
    TX_CHOICES = [
        (TX_EARN, "Earned"),
        (TX_SPEND, "Spent / Redeemed"),
    ]

    wallet = models.ForeignKey(
        SmartCoinWallet,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    amount = models.PositiveIntegerField()
    tx_type = models.CharField(max_length=10, choices=TX_CHOICES)
    reason = models.CharField(max_length=160)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        sign = "+" if self.tx_type == self.TX_EARN else "-"
        return f"{sign}{self.amount} SmartCoins ({self.reason})"


def award_smartcoins(user, amount: int, reason: str) -> SmartCoinWallet:
    """Atomically credit SmartCoins inside a single database transaction."""
    if amount <= 0:
        wallet, _ = SmartCoinWallet.objects.get_or_create(user=user)
        return wallet

    with transaction.atomic():
        wallet, _ = SmartCoinWallet.objects.select_for_update().get_or_create(user=user)
        wallet.balance += amount
        wallet.save(update_fields=["balance", "updated_at"])
        SmartCoinTransaction.objects.create(
            wallet=wallet,
            amount=amount,
            tx_type=SmartCoinTransaction.TX_EARN,
            reason=reason[:160],
        )
    return wallet


class AssessmentRecord(models.Model):
    TERM_CHOICES = [
        ("TERM_1", "First Term"),
        ("TERM_2", "Second Term"),
        ("TERM_3", "Third Term"),
    ]

    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="erp_assessment_records",
    )
    parent = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="erp_child_assessment_records",
    )
    school_name = models.CharField(max_length=160, blank=True, default="")
    session_label = models.CharField(max_length=25, default="2026/2027")
    term = models.CharField(max_length=10, choices=TERM_CHOICES, default="TERM_1")
    subject = models.CharField(max_length=80)
    ca1_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    ca2_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    exam_score = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    teacher_remark = models.CharField(max_length=200, blank=True, default="")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["subject", "id"]
        unique_together = ("student", "session_label", "term", "subject")

    @property
    def total_score(self) -> Decimal:
        # 20 CA1 + 20 CA2 + 60 Exam = 100
        return self.ca1_score + self.ca2_score + self.exam_score

    @property
    def grade_letter(self) -> str:
        total = self.total_score
        if total >= Decimal("70"):
            return "A"
        if total >= Decimal("60"):
            return "B"
        if total >= Decimal("50"):
            return "C"
        if total >= Decimal("45"):
            return "D"
        if total >= Decimal("40"):
            return "E"
        return "F"

    def __str__(self):
        return f"{self.student} - {self.subject} ({self.total_score}%)"
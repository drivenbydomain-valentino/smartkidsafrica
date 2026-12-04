from decimal import Decimal
from django.contrib.auth import get_user_model
from django.test import TestCase
from .models import AssessmentRecord, SmartCoinWallet, award_smartcoins

User = get_user_model()


class ErpBatch2Tests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(username="student_ng", password="password123")

    def test_assessment_total_and_grade(self):
        rec = AssessmentRecord.objects.create(
            student=self.student,
            subject="Mathematics",
            ca1_score=Decimal("16.00"),
            ca2_score=Decimal("18.00"),
            exam_score=Decimal("42.00"),
        )
        self.assertEqual(rec.total_score, Decimal("76.00"))
        self.assertEqual(rec.grade_letter, "A")

    def test_award_smartcoins_credits_wallet_and_ledger(self):
        wallet = award_smartcoins(self.student, 25, "CBT mock completion")
        self.assertEqual(wallet.balance, 25)
        self.assertEqual(wallet.transactions.count(), 1)
        self.assertEqual(SmartCoinWallet.objects.get(user=self.student).balance, 25)
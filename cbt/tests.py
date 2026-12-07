from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from cbt.models import (
    CBTExamSubscription,
    CBTPaymentRecord,
    ExamAttempt,
    ExamCategoryPlan,
    ExamPaper,
    ExamSubject,
    Question,
)

User = get_user_model()


def _create_subscription_for_test(
    user, stream="science", is_active=True, category_plans=None, subjects=None
):
    plans = list(category_plans or [])
    sub_list = list(subjects or [])
    now = timezone.now()

    sub, _ = CBTExamSubscription.objects.get_or_create(
        user=user,
        defaults={
            "stream": stream,
            "is_active": is_active,
            "starts_at": now - timedelta(days=1),
            "expires_at": now + timedelta(days=30),
        },
    )
    sub.stream = stream
    sub.is_active = is_active
    sub.starts_at = now - timedelta(days=1)
    sub.expires_at = now + timedelta(days=30)
    sub.save()

    sub.subscribed_exams.set(plans)
    sub.active_subjects.set(sub_list)
    return sub


def _create_payment_record_for_test(user, subscription, amount_ngn=5000):
    field_names = {f.name for f in CBTPaymentRecord._meta.fields}
    kwargs = {}

    if "user" in field_names:
        kwargs["user"] = user
    if "subscription" in field_names:
        kwargs["subscription"] = subscription
    if "amount_ngn" in field_names:
        kwargs["amount_ngn"] = amount_ngn
    elif "amount" in field_names:
        kwargs["amount"] = amount_ngn
    if "status" in field_names:
        kwargs["status"] = "paid"
    if "reference" in field_names:
        kwargs["reference"] = f"CBT-TEST-{user.id}"

    return CBTPaymentRecord.objects.create(**kwargs)


class CBTWorkflowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="cbt_candidate",
            password="StrongPass123!",
        )
        self.waec_plan = ExamCategoryPlan.objects.create(
            exam_body="WAEC",
            title="WAEC O-Level (SSCE)",
            country_code="NG",
            default_syllabus="WAEC Syllabus",
            price_ngn=5000,
            is_active=True,
        )
        self.neco_plan = ExamCategoryPlan.objects.create(
            exam_body="NECO",
            title="NECO Senior School Certificate",
            country_code="NG",
            default_syllabus="NECO Syllabus",
            price_ngn=4500,
            is_active=True,
        )
        self.math_subj = ExamSubject.objects.create(
            exam_category=self.waec_plan,
            name="Mathematics",
            stream="science",
            is_active=True,
        )
        self.neco_math_subj = ExamSubject.objects.create(
            exam_category=self.neco_plan,
            name="Mathematics",
            stream="science",
            is_active=True,
        )
        self.waec_math_paper = ExamPaper.objects.create(
            title="WAEC Mathematics Past Set 1",
            exam_body="WAEC",
            subject="Mathematics",
            stream="science",
            country_code="NG",
            syllabus_tag="WAEC Core",
            duration_minutes=60,
            is_published=True,
        )
        self.neco_math_paper = ExamPaper.objects.create(
            title="NECO Mathematics Past Set 1",
            exam_body="NECO",
            subject="Mathematics",
            stream="science",
            country_code="NG",
            syllabus_tag="NECO Core",
            duration_minutes=60,
            is_published=True,
        )
        self.q1 = Question.objects.create(
            paper=self.waec_math_paper,
            order=1,
            topic="Algebra",
            prompt="Solve for x: 2x + 4 = 10",
            option_a="2",
            option_b="3",
            option_c="4",
            option_d="5",
            correct_option="B",
            explanation="2x = 6 so x = 3.",
        )
        self.q2 = Question.objects.create(
            paper=self.waec_math_paper,
            order=2,
            topic="Geometry",
            prompt="Sum of angles in a triangle in degrees is?",
            option_a="90",
            option_b="180",
            option_c="270",
            option_d="360",
            correct_option="B",
            explanation="Interior angles of a triangle sum to 180 degrees.",
        )

    def test_unsubscribed_user_is_gated_from_paper(self):
        self.client.force_login(self.user)
        resp = self.client.get(
            reverse("cbt:cbt_paper_start", args=[self.waec_math_paper.id])
        )
        self.assertRedirects(resp, reverse("cbt:cbt_subscribe"))

    def test_subscription_unlocks_matching_exam_and_subject(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("cbt:cbt_subscribe"),
            data={
                "stream": "science",
                "plan_ids": [str(self.waec_plan.id)],
                "subject_ids": [str(self.math_subj.id)],
                "confirm_payment": "1",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/cbt/paper/", resp.url)

        sub = CBTExamSubscription.objects.get(user=self.user)
        self.assertTrue(sub.is_active)

        redirected_paper_resp = self.client.get(resp.url)
        self.assertEqual(redirected_paper_resp.status_code, 200)

        allowed = self.client.get(
            reverse("cbt:cbt_paper_start", args=[self.waec_math_paper.id])
        )
        self.assertEqual(allowed.status_code, 200)

        blocked = self.client.get(
            reverse("cbt:cbt_paper_start", args=[self.neco_math_paper.id])
        )
        self.assertRedirects(blocked, reverse("cbt:cbt_subscribe"))

    def test_save_submit_grading_study_plan_and_retake(self):
        self.client.force_login(self.user)
        sub = _create_subscription_for_test(
            self.user,
            stream="science",
            is_active=True,
            category_plans=[self.waec_plan],
            subjects=[self.math_subj],
        )
        self.assertTrue(sub.can_access_paper(self.waec_math_paper))

        url = reverse("cbt:cbt_paper_start", args=[self.waec_math_paper.id])

        # Save draft answer
        save_resp = self.client.post(
            url,
            data={"action": "save", f"question_{self.q1.id}": "B"},
        )
        self.assertEqual(save_resp.status_code, 302)
        self.assertNotEqual(save_resp.url, reverse("cbt:cbt_subscribe"))

        draft = (
            ExamAttempt.objects.filter(user=self.user, paper=self.waec_math_paper)
            .order_by("-id")
            .first()
        )
        self.assertIsNotNone(draft)
        self.assertFalse(draft.is_submitted)
        self.assertEqual(draft.answers_json, {str(self.q1.id): "B"})

        # Submit with 1 right, 1 wrong
        submit_resp = self.client.post(
            url,
            data={
                "action": "submit",
                f"question_{self.q1.id}": "B",
                f"question_{self.q2.id}": "A",
            },
        )
        self.assertEqual(submit_resp.status_code, 302)
        graded = ExamAttempt.objects.get(id=draft.id)
        self.assertTrue(graded.is_submitted)
        self.assertEqual(graded.score, 1)
        self.assertEqual(graded.total_questions, 2)
        self.assertIn("Geometry", graded.ai_study_plan or "")

        # Retake starts a new unsubmitted attempt while keeping prior score
        retake_resp = self.client.post(url, data={"action": "retake"})
        self.assertEqual(retake_resp.status_code, 302)
        attempts = list(
            ExamAttempt.objects.filter(
                user=self.user, paper=self.waec_math_paper
            ).order_by("-id")
        )
        self.assertEqual(len(attempts), 2)
        self.assertFalse(attempts[0].is_submitted)
        self.assertEqual(attempts[0].score, 0)
        self.assertTrue(attempts[1].is_submitted)
        self.assertEqual(attempts[1].score, 1)

    def test_dashboard_renders_recent_attempts_and_recent_payments(self):
        self.client.force_login(self.user)
        sub = _create_subscription_for_test(
            self.user,
            stream="science",
            is_active=True,
            category_plans=[self.waec_plan],
            subjects=[self.math_subj],
        )
        payment = _create_payment_record_for_test(
            self.user,
            subscription=sub,
            amount_ngn=self.waec_plan.price_ngn,
        )
        attempt = ExamAttempt.objects.create(
            user=self.user,
            paper=self.waec_math_paper,
            answers_json={str(self.q1.id): "B", str(self.q2.id): "A"},
            score=1,
            total_questions=2,
            is_submitted=True,
            ai_study_plan="Revise Geometry triangle angle rules.",
        )

        resp = self.client.get(reverse("cbt:cbt_dashboard"))
        self.assertEqual(resp.status_code, 200)

        # Verify context keys when present in cbt_dashboard_view
        if "recent_attempts" in resp.context:
            attempt_ids = [item.id for item in resp.context["recent_attempts"]]
            self.assertIn(attempt.id, attempt_ids)
        if "recent_payments" in resp.context:
            payment_ids = [item.id for item in resp.context["recent_payments"]]
            self.assertIn(payment.id, payment_ids)

        # Verify rendered HTML shows the attempt paper title and payment amount
        html = resp.content.decode("utf-8")
        self.assertIn(self.waec_math_paper.title, html)
        self.assertTrue(
            "5,000" in html or "5000" in html,
            msg="Expected payment amount 5,000 or 5000 in rendered dashboard HTML.",
        )

    def test_multi_exam_subscription_redirect_and_paper_access(self):
        self.client.force_login(self.user)
        resp = self.client.post(
            reverse("cbt:cbt_subscribe"),
            data={
                "stream": "science",
                "plan_ids": [str(self.waec_plan.id), str(self.neco_plan.id)],
                "subject_ids": [str(self.math_subj.id), str(self.neco_math_subj.id)],
                "confirm_payment": "1",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/cbt/paper/", resp.url)

        sub = CBTExamSubscription.objects.get(user=self.user)
        self.assertTrue(sub.is_active)

        redirected_paper_resp = self.client.get(resp.url)
        self.assertEqual(redirected_paper_resp.status_code, 200)

        waec_resp = self.client.get(
            reverse("cbt:cbt_paper_start", args=[self.waec_math_paper.id])
        )
        self.assertEqual(waec_resp.status_code, 200)

        neco_resp = self.client.get(
            reverse("cbt:cbt_paper_start", args=[self.neco_math_paper.id])
        )
        self.assertEqual(neco_resp.status_code, 200)

    def test_subscription_falls_back_to_dashboard_when_no_paper_published(self):
        self.client.force_login(self.user)
        ExamPaper.objects.filter(exam_body="WAEC").update(is_published=False)

        resp = self.client.post(
            reverse("cbt:cbt_subscribe"),
            data={
                "stream": "science",
                "plan_ids": [str(self.waec_plan.id)],
                "subject_ids": [str(self.math_subj.id)],
                "confirm_payment": "1",
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.assertIn(reverse("cbt:cbt_dashboard"), resp.url)
        self.assertIn("stream=science", resp.url)
        self.assertIn("exam_body=WAEC", resp.url)
        self.assertIn(f"subject_id={self.math_subj.id}", resp.url)
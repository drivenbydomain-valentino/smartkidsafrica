import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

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


@pytest.fixture
def user(db):
    return User.objects.create_user(username="cbt_candidate", password="StrongPass123!")


@pytest.fixture
def catalog_data(db):
    waec_plan = ExamCategoryPlan.objects.create(
        exam_body="WAEC",
        title="WAEC O-Level (SSCE)",
        country_code="NG",
        default_syllabus="WAEC Syllabus",
        price_ngn=5000,
        is_active=True,
    )
    neco_plan = ExamCategoryPlan.objects.create(
        exam_body="NECO",
        title="NECO Senior School Certificate",
        country_code="NG",
        default_syllabus="NECO Syllabus",
        price_ngn=4500,
        is_active=True,
    )
    math_subj = ExamSubject.objects.create(
        name="Mathematics",
        stream="science",
        is_active=True,
    )
    bio_subj = ExamSubject.objects.create(
        name="Biology",
        stream="science",
        is_active=True,
    )
    waec_math_paper = ExamPaper.objects.create(
        title="WAEC Mathematics Past Set 1",
        exam_body="WAEC",
        subject="Mathematics",
        stream="science",
        country_code="NG",
        syllabus_tag="WAEC Core",
        duration_minutes=60,
        is_published=True,
    )
    waec_bio_paper = ExamPaper.objects.create(
        title="WAEC Biology Past Set 1",
        exam_body="WAEC",
        subject="Biology",
        stream="science",
        country_code="NG",
        syllabus_tag="WAEC Core",
        duration_minutes=45,
        is_published=True,
    )
    neco_math_paper = ExamPaper.objects.create(
        title="NECO Mathematics Past Set 1",
        exam_body="NECO",
        subject="Mathematics",
        stream="science",
        country_code="NG",
        syllabus_tag="NECO Core",
        duration_minutes=60,
        is_published=True,
    )

    q1 = Question.objects.create(
        paper=waec_math_paper,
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
    q2 = Question.objects.create(
        paper=waec_math_paper,
        order=2,
        topic="Geometry",
        prompt="Sum of angles in a triangle in degrees is?",
        option_a="90",
        option_b="180",
        option_c="270",
        option_d="360",
        correct_option="B",
        explanation="Interior angles of a Euclidean triangle sum to 180 degrees.",
    )

    return {
        "waec_plan": waec_plan,
        "neco_plan": neco_plan,
        "math_subj": math_subj,
        "bio_subj": bio_subj,
        "waec_math_paper": waec_math_paper,
        "waec_bio_paper": waec_bio_paper,
        "neco_math_paper": neco_math_paper,
        "q1": q1,
        "q2": q2,
    }


@pytest.mark.django_db
def test_dashboard_and_paper_gating_for_unsubscribed_user(client, user, catalog_data):
    client.force_login(user)

    dash_url = reverse("cbt:cbt_dashboard")
    resp = client.get(dash_url, {"stream": "science", "exam_body": "WAEC"})
    assert resp.status_code == 200
    assert resp.context["can_practice_current"] is False

    paper_url = reverse("cbt:cbt_paper_start", args=[catalog_data["waec_math_paper"].id])
    gated_resp = client.get(paper_url)
    assert gated_resp.status_code == 302
    assert gated_resp.url == reverse("cbt:cbt_subscribe")


@pytest.mark.django_db
def test_subscribe_view_activates_selected_exam_and_subject_and_records_payment(client, user, catalog_data):
    client.force_login(user)

    sub_url = reverse("cbt:cbt_subscribe")
    post_data = {
        "stream": "science",
        "exam_bodies": ["WAEC"],
        "subjects": [str(catalog_data["math_subj"].id)],
    }
    resp = client.post(sub_url, data=post_data)
    assert resp.status_code == 302

    sub = CBTExamSubscription.objects.get(user=user)
    assert sub.is_active is True
    assert "WAEC" in (sub.active_exam_bodies or [])
    assert catalog_data["math_subj"].id in list(sub.selected_subjects.values_list("id", flat=True))

    assert CBTPaymentRecord.objects.filter(user=user).exists()

    # Subscribed paper is accessible; unsubscribed NECO paper remains gated
    allowed_resp = client.get(reverse("cbt:cbt_paper_start", args=[catalog_data["waec_math_paper"].id]))
    assert allowed_resp.status_code == 200

    blocked_resp = client.get(reverse("cbt:cbt_paper_start", args=[catalog_data["neco_math_paper"].id]))
    assert blocked_resp.status_code == 302
    assert blocked_resp.url == reverse("cbt:cbt_subscribe")


@pytest.mark.django_db
def test_paper_save_grade_and_retake_flow(client, user, catalog_data):
    client.force_login(user)

    sub = CBTExamSubscription.objects.create(
        user=user,
        stream="science",
        is_active=True,
        active_exam_bodies=["WAEC"],
    )
    sub.selected_subjects.add(catalog_data["math_subj"])

    paper = catalog_data["waec_math_paper"]
    q1 = catalog_data["q1"]
    q2 = catalog_data["q2"]
    paper_url = reverse("cbt:cbt_paper_start", args=[paper.id])

    # 1. Save partial progress without submitting
    save_resp = client.post(
        paper_url,
        data={
            "action": "save",
            f"question_{q1.id}": "B",
        },
    )
    assert save_resp.status_code == 302

    draft_attempt = ExamAttempt.objects.get(user=user, paper=paper)
    assert draft_attempt.is_submitted is False
    assert draft_attempt.answers_json == {str(q1.id): "B"}

    # 2. Submit answers (1 correct, 1 incorrect) and verify score + study plan
    submit_resp = client.post(
        paper_url,
        data={
            "action": "submit",
            f"question_{q1.id}": "B",
            f"question_{q2.id}": "A",
        },
    )
    assert submit_resp.status_code == 302

    submitted_attempt = ExamAttempt.objects.get(id=draft_attempt.id)
    assert submitted_attempt.is_submitted is True
    assert submitted_attempt.score == 1
    assert submitted_attempt.total_questions == 2
    assert "Geometry" in (submitted_attempt.ai_study_plan or "")

    # 3. Retake creates a fresh unsubmitted ExamAttempt while keeping prior attempt
    retake_resp = client.post(paper_url, data={"action": "retake"})
    assert retake_resp.status_code == 302

    attempts_qs = ExamAttempt.objects.filter(user=user, paper=paper).order_by("-id")
    assert attempts_qs.count() == 2

    latest_attempt = attempts_qs.first()
    previous_attempt = attempts_qs.last()
    assert latest_attempt.id != previous_attempt.id
    assert latest_attempt.is_submitted is False
    assert latest_attempt.score == 0
    assert latest_attempt.answers_json == {}
    assert previous_attempt.is_submitted is True
    assert previous_attempt.score == 1
# cbt/views.py
import json
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST
from .models import ExamAttempt, ExamPaper


@login_required
def cbt_home(request):
    papers = ExamPaper.objects.filter(is_published=True)
    return render(request, "cbt/home.html", {"papers": papers})


@login_required
def take_exam(request, paper_id):
    paper = get_object_or_404(ExamPaper, id=paper_id, is_published=True)
    attempt, _ = ExamAttempt.objects.get_or_create(
        user=request.user,
        paper=paper,
        is_submitted=False,
        defaults={"total_questions": paper.questions.count()},
    )

    questions_payload = [
        {
            "id": q.id,
            "order": q.order,
            "topic": q.topic,
            "prompt": q.prompt,
            "options": {
                "A": q.option_a,
                "B": q.option_b,
                "C": q.option_c,
                "D": q.option_d,
            },
        }
        for q in paper.questions.all()
    ]

    return render(
        request,
        "cbt/exam_room.html",
        {
            "paper": paper,
            "attempt": attempt,
            "questions_json": json.dumps(questions_payload),
            "saved_answers_json": json.dumps(attempt.answers_json or {}),
        },
    )


@login_required
@require_POST
def sync_progress(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt, id=attempt_id, user=request.user)
    if attempt.is_submitted:
        return JsonResponse({"status": "already_submitted"})

    try:
        payload = json.loads(request.body.decode("utf-8"))
        answers = payload.get("answers", {})
        if isinstance(answers, dict):
            attempt.answers_json = answers
            attempt.save(update_fields=["answers_json", "updated_at"])
        return JsonResponse({"status": "synced"})
    except json.JSONDecodeError:
        return JsonResponse({"status": "invalid_json"}, status=400)


@login_required
@require_POST
def submit_exam(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt, id=attempt_id, user=request.user)
    try:
        payload = json.loads(request.body.decode("utf-8"))
        answers = payload.get("answers", attempt.answers_json or {})
    except json.JSONDecodeError:
        answers = attempt.answers_json or {}

    questions = list(attempt.paper.questions.all())
    score = 0
    missed_topics = {}
    review_items = []

    for q in questions:
        chosen = answers.get(str(q.id))
        is_correct = chosen == q.correct_option
        if is_correct:
            score += 1
        elif q.topic:
            missed_topics[q.topic] = missed_topics.get(q.topic, 0) + 1
        review_items.append(
            {
                "order": q.order,
                "prompt": q.prompt,
                "chosen": chosen or "Unanswered",
                "correct": q.correct_option,
                "is_correct": is_correct,
                "explanation": q.explanation,
            }
        )

    attempt.answers_json = answers
    attempt.score = score
    attempt.total_questions = len(questions)
    attempt.is_submitted = True
    attempt.save()

    return render(
        request,
        "cbt/partials/result_fragment.html",
        {
            "attempt": attempt,
            "review_items": review_items,
            "missed_topics": missed_topics,
        },
    )

# Append to cbt/views.py
from .graph import diagnostic_graph


@login_required
def ai_diagnostic(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt, id=attempt_id, user=request.user)

    if not attempt.ai_study_plan:
        missed_topics = {}
        answers = attempt.answers_json or {}
        for q in attempt.paper.questions.all():
            if answers.get(str(q.id)) != q.correct_option and q.topic:
                missed_topics[q.topic] = missed_topics.get(q.topic, 0) + 1

        try:
            result = diagnostic_graph.invoke(
                {
                    "exam_body": attempt.paper.exam_body,
                    "subject": attempt.paper.subject,
                    "score": attempt.score,
                    "total_questions": attempt.total_questions,
                    "missed_topics": missed_topics,
                    "study_plan": "",
                }
            )
            attempt.ai_study_plan = result.get("study_plan", "")
            attempt.save(update_fields=["ai_study_plan", "updated_at"])
        except Exception:
            return render(
                request,
                "cbt/partials/diagnostic_body.html",
                {
                    "plan_html": "<li>Focus daily timed drills on your missed syllabus topics and review past-question marking schemes.</li>"
                },
            )

    return render(
        request,
        "cbt/partials/diagnostic_body.html",
        {"plan_html": attempt.ai_study_plan},
    )
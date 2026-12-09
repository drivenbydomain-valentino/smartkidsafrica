import json
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_POST

from .models import CodeSubmission, CodingLesson, CourseTrack, StudentEnrollment

FALLBACK_TRACKS = [
    {
        "slug": "javascript-basic-to-intermediate",
        "title": "JavaScript: Basic to Intermediate + Real-World Projects",
        "language": "javascript",
        "language_label": "JavaScript",
        "level_tag": "Basic - Intermediate",
        "summary": "Start with free samples, then unlock basic-to-intermediate lessons and real-world projects like a Market Receipt & Change Calculator.",
        "price_ngn": 5000,
        "school_price_ngn": 45000,
        "starter_code": '// SmartTech JS Sandbox - Write any JavaScript code freely\nconst learner = "Tunde";\nconst items = [2500, 1500, 3000];\nconst total = items.reduce((sum, n) => sum + n, 0);\n\nconsole.log(`${learner} total: NGN ${total}`);\n',
    },
    {
        "slug": "python-basic-to-intermediate",
        "title": "Python: Basic to Intermediate + Real-World Projects",
        "language": "python",
        "language_label": "Python",
        "level_tag": "Basic - Intermediate",
        "summary": "Start with free samples, then unlock basic-to-intermediate lessons and real-world projects like a Student Grade & Score Analyzer.",
        "price_ngn": 7500,
        "school_price_ngn": 65000,
        "starter_code": '# SmartTech Python Lab - Write any Python code freely\nscores = [78, 85, 92, 88]\navg_score = sum(scores) / len(scores)\n\nprint("Scores:", scores)\nprint("Average:", avg_score)\n',
    },
]


def _get_tracks():
    db_tracks = list(CourseTrack.objects.filter(is_active=True).prefetch_related("lessons"))
    if db_tracks:
        return db_tracks
    return FALLBACK_TRACKS


def _is_enrolled(request, track):
    session_slugs = set(request.session.get("smarttech_enrolled_slugs", []))
    if track.slug in session_slugs:
        return True
    if request.user.is_authenticated:
        return StudentEnrollment.objects.filter(
            user=request.user, track=track, is_active=True
        ).exists()
    return False


def _can_access_lesson(request, track, lesson):
    if lesson.is_free_preview:
        return True
    return _is_enrolled(request, track)


def _get_guest_submissions(request):
    return request.session.get("smarttech_submissions", {})


def _ensure_smarttech_session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def _has_submission_session_key():
    return any(
        getattr(f, "name", None) == "session_key" for f in CodeSubmission._meta.fields
    )


def _get_guest_db_submissions(request, lessons):
    if request.user.is_authenticated or not _has_submission_session_key():
        return {}
    session_key = request.session.session_key
    if not session_key:
        return {}

    lesson_ids = [item.id for item in lessons if getattr(item, "id", None) is not None]
    if not lesson_ids:
        return {}

    qs = (
        CodeSubmission.objects.filter(
            lesson_id__in=lesson_ids,
            user__isnull=True,
            session_key=session_key,
        )
        .order_by("-updated_at", "-id")
    )

    by_lesson = {}
    for sub in qs:
        key = str(sub.lesson_id)
        if key not in by_lesson:
            by_lesson[key] = sub
    return by_lesson


def _extract_code_submission_payload(request):
    """Extract (code, output) from JSON fetch calls or URL-encoded offline replays."""
    content_type = (request.content_type or "").lower()

    if "application/json" in content_type and request.body:
        try:
            data = json.loads(request.body.decode("utf-8"))
            if isinstance(data, dict):
                return (
                    str(data.get("code") or ""),
                    str(data.get("output") or ""),
                )
        except (ValueError, UnicodeDecodeError):
            pass

    return (
        str(request.POST.get("code") or ""),
        str(request.POST.get("output") or ""),
    )


def _upsert_code_submission(request, lesson, code, output_log, passed):
    """Persist submission scoped to user or session_key without creating duplicates."""
    guest_subs = dict(_get_guest_submissions(request))
    guest_subs[str(lesson.id)] = {
        "submitted_code": code,
        "code": code,
        "output_log": output_log,
        "passed": passed,
    }
    request.session["smarttech_submissions"] = guest_subs
    request.session.modified = True

    if request.user.is_authenticated:
        submission, _ = CodeSubmission.objects.update_or_create(
            lesson=lesson,
            user=request.user,
            defaults={
                "submitted_code": code,
                "output_log": output_log,
                "passed": passed,
            },
        )
        return submission

    session_key = _ensure_smarttech_session_key(request)
    if _has_submission_session_key():
        existing = (
            CodeSubmission.objects.filter(
                lesson=lesson,
                user__isnull=True,
                session_key=session_key,
            )
            .order_by("-id")
            .first()
        )
        if existing:
            existing.submitted_code = code
            existing.output_log = output_log
            existing.passed = passed
            existing.save()
            return existing
        return CodeSubmission.objects.create(
            lesson=lesson,
            user=None,
            session_key=session_key,
            submitted_code=code,
            output_log=output_log,
            passed=passed,
        )

    return None


def smarttech_dashboard(request):
    tracks = _get_tracks()
    using_fallback = not CourseTrack.objects.filter(is_active=True).exists()
    session_slugs = set(request.session.get("smarttech_enrolled_slugs", []))
    enrolled_slugs = set(session_slugs)

    if not using_fallback and request.user.is_authenticated:
        db_enrolled = StudentEnrollment.objects.filter(
            user=request.user, is_active=True
        ).values_list("track__slug", flat=True)
        enrolled_slugs.update(db_enrolled)

    return render(
        request,
        "smarttech/dashboard.html",
        {
            "tracks": tracks,
            "using_fallback": using_fallback,
            "enrolled_slugs": enrolled_slugs,
        },
    )


def course_detail(request, slug):
    track = get_object_or_404(CourseTrack, slug=slug, is_active=True)
    lessons = list(track.lessons.order_by("order"))
    enrolled = _is_enrolled(request, track)
    guest_subs = _get_guest_submissions(request)
    guest_db_subs = _get_guest_db_submissions(request, lessons)

    db_subs = {}
    if request.user.is_authenticated:
        for sub in CodeSubmission.objects.filter(user=request.user, lesson__in=lessons):
            db_subs[str(sub.lesson_id)] = sub.passed

    lesson_rows = []
    for item in lessons:
        lid = str(item.id)
        unlocked = _can_access_lesson(request, track, item)
        if request.user.is_authenticated:
            passed = db_subs.get(lid, False)
        elif lid in guest_db_subs:
            passed = bool(guest_db_subs[lid].passed)
        else:
            passed = bool(guest_subs.get(lid, {}).get("passed", False))

        is_project = "project" in item.title.lower() or item.order >= 6
        lesson_rows.append(
            {
                "lesson": item,
                "unlocked": unlocked,
                "passed": passed,
                "is_project": is_project,
            }
        )

    return render(
        request,
        "smarttech/course_detail.html",
        {
            "track": track,
            "lessons": lessons,
            "lesson_rows": lesson_rows,
            "enrolled": enrolled,
        },
    )


def sandbox_runner(request, slug=None, lesson_id=None):
    selected_track = None
    lesson = None
    submission = None
    unlocked = True

    if slug:
        selected_track = get_object_or_404(CourseTrack, slug=slug, is_active=True)
        if lesson_id:
            lesson = get_object_or_404(CodingLesson, id=lesson_id, track=selected_track)
        else:
            lesson = selected_track.lessons.order_by("order").first()

        if lesson and not _can_access_lesson(request, selected_track, lesson):
            messages.info(
                request,
                f"Subscribe to {selected_track.title} to unlock full lessons and subscriber projects. Starting on a free sample lesson.",
            )
            preview_lesson = selected_track.lessons.filter(is_free_preview=True).order_by("order").first()
            if preview_lesson:
                lesson = preview_lesson
            else:
                unlocked = False

    guest_subs = _get_guest_submissions(request)
    if lesson:
        if request.user.is_authenticated:
            submission = (
                CodeSubmission.objects.filter(user=request.user, lesson=lesson)
                .order_by("-updated_at", "-id")
                .first()
            )
        else:
            guest_db_map = _get_guest_db_submissions(request, [lesson])
            submission = guest_db_map.get(str(lesson.id)) or guest_subs.get(str(lesson.id))

    if selected_track:
        if isinstance(submission, CodeSubmission) and submission.submitted_code:
            code_template = submission.submitted_code
        elif isinstance(submission, dict) and submission.get("submitted_code"):
            code_template = submission["submitted_code"]
        elif lesson and lesson.starter_code:
            code_template = lesson.starter_code
        else:
            code_template = (
                FALLBACK_TRACKS[1]["starter_code"]
                if selected_track.language == "python"
                else FALLBACK_TRACKS[0]["starter_code"]
            )
        language = selected_track.language
        title = lesson.title if lesson else selected_track.title
        prompt = lesson.prompt if lesson else selected_track.summary
    else:
        language = (request.GET.get("lang") or "javascript").lower()
        if language not in {"javascript", "python"}:
            language = "javascript"
        fallback_item = FALLBACK_TRACKS[1] if language == "python" else FALLBACK_TRACKS[0]
        code_template = fallback_item["starter_code"]
        title = fallback_item["title"]
        prompt = "Write and run any custom code freely, or load a sample template."

    return render(
        request,
        "smarttech/sandbox.html",
        {
            "selected_track": selected_track,
            "lesson": lesson,
            "submission": submission,
            "unlocked": unlocked,
            "language": language,
            "title": title,
            "prompt": prompt,
            "code_template": code_template,
        },
    )


@require_POST
def submit_lesson_code(request, lesson_id):
    lesson = get_object_or_404(CodingLesson, id=lesson_id)
    code, output_log = _extract_code_submission_payload(request)

    if not code.strip():
        return JsonResponse(
            {"ok": False, "error": "Code cannot be empty."},
            status=400,
        )

    expected = (getattr(lesson, "expected_output_contains", "") or "").strip()
    passed = bool(expected and expected in output_log)

    submission = _upsert_code_submission(request, lesson, code, output_log, passed)

    feedback = (
        f'Output matched target "{expected}".'
        if passed
        else "Progress saved. Check target output in console to complete."
    )

    updated_at_str = (
        timezone.localtime(submission.updated_at).strftime("%Y-%m-%d %H:%M")
        if submission is not None and getattr(submission, "updated_at", None)
        else timezone.localtime().strftime("%Y-%m-%d %H:%M")
    )

    return JsonResponse(
        {
            "ok": True,
            "passed": passed,
            "feedback": feedback,
            "updated_at": updated_at_str,
        }
    )


def smarttech_pricing(request):
    tracks = _get_tracks()
    session_slugs = set(request.session.get("smarttech_enrolled_slugs", []))
    enrolled_slugs = set(session_slugs)
    if request.user.is_authenticated:
        db_enrolled = StudentEnrollment.objects.filter(
            user=request.user, is_active=True
        ).values_list("track__slug", flat=True)
        enrolled_slugs.update(db_enrolled)

    return render(
        request,
        "smarttech/pricing.html",
        {
            "tracks": tracks,
            "enrolled_slugs": enrolled_slugs,
        },
    )


def enroll_track(request, slug):
    track = get_object_or_404(CourseTrack, slug=slug, is_active=True)
    plan_type = request.POST.get("plan_type") or ("free_preview" if track.price_ngn == 0 else "student_pro")

    session_slugs = list(dict.fromkeys(request.session.get("smarttech_enrolled_slugs", []) + [track.slug]))
    request.session["smarttech_enrolled_slugs"] = session_slugs
    request.session.modified = True

    if request.user.is_authenticated:
        StudentEnrollment.objects.update_or_create(
            user=request.user,
            track=track,
            defaults={"plan_type": plan_type, "is_active": True},
        )

    messages.success(
        request,
        f"Subscribed to {track.title}! Full lessons and subscriber projects are unlocked.",
    )
    next_lesson = track.lessons.filter(is_free_preview=False).order_by("order").first() or track.lessons.order_by("order").first()
    if next_lesson:
        return redirect("smarttech:sandbox_lesson", slug=track.slug, lesson_id=next_lesson.id)
    return redirect("smarttech:course_detail", slug=track.slug)


@cache_control(max_age=86400)
def smarttech_favicon(request):
    logo_path = Path(settings.BASE_DIR) / "static" / "image" / "smarttech_logo.jpeg"
    if not logo_path.exists():
        raise Http404("SmartTech logo not found")
    return FileResponse(open(logo_path, "rb"), content_type="image/jpeg")


@cache_control(max_age=86400)
def smarttech_manifest(request):
    logo_url = static("image/smarttech_logo.jpeg")
    manifest_data = {
        "name": "SmartTech Academy & Code Sandbox",
        "short_name": "SmartTech",
        "description": "JavaScript & Python coding tracks, interactive sandbox, and school tech labs by SmartKids Africa.",
        "start_url": reverse("smarttech:dashboard"),
        "scope": "/",
        "display": "standalone",
        "background_color": "#123c8c",
        "theme_color": "#123c8c",
        "icons": [
            {
                "src": logo_url,
                "sizes": "192x192",
                "type": "image/jpeg",
                "purpose": "any maskable",
            },
            {
                "src": logo_url,
                "sizes": "512x512",
                "type": "image/jpeg",
                "purpose": "any maskable",
            },
        ],
    }
    return JsonResponse(manifest_data, content_type="application/manifest+json")


@cache_control(max_age=3600)
def smarttech_service_worker(request):
    logo_url = static("image/smarttech_logo.jpeg")
    dashboard_url = reverse("smarttech:dashboard")
    sandbox_url = reverse("smarttech:sandbox")
    pricing_url = reverse("smarttech:pricing")

    sw_script = f"""const CACHE_NAME = "smarttech-pwa-v1";
const PRECACHE_URLS = [
  "{dashboard_url}",
  "{sandbox_url}",
  "{pricing_url}",
  "{logo_url}",
  "/favicon.ico",
  "/manifest.json"
];

self.addEventListener("install", (event) => {{
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(PRECACHE_URLS)).catch(() => {{}})
  );
  self.skipWaiting();
}});

self.addEventListener("activate", (event) => {{
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      )
    )
  );
  self.clients.claim();
}});

self.addEventListener("fetch", (event) => {{
  if (event.request.method !== "GET") return;
  const reqUrl = new URL(event.request.url);
  if (reqUrl.origin !== self.location.origin) return;

  event.respondWith(
    caches.match(event.request).then((cached) => {{
      const networkFetch = fetch(event.request)
        .then((response) => {{
          if (response && response.status === 200 && response.type === "basic") {{
            const clone = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
          }}
          return response;
        }})
        .catch(() => cached || caches.match("{dashboard_url}"));

      return cached || networkFetch;
    }})
  );
}});
"""
    return HttpResponse(
        sw_script,
        content_type="application/javascript; charset=utf-8",
        headers={"Service-Worker-Allowed": "/"},
    )
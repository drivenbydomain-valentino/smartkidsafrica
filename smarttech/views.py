import json
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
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

    db_subs = {}
    if request.user.is_authenticated:
        for sub in CodeSubmission.objects.filter(user=request.user, lesson__in=lessons):
            db_subs[str(sub.lesson_id)] = sub.passed

    lesson_rows = []
    for item in lessons:
        unlocked = _can_access_lesson(request, track, item)
        passed = db_subs.get(str(item.id), guest_subs.get(str(item.id), {}).get("passed", False))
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
            submission = CodeSubmission.objects.filter(user=request.user, lesson=lesson).first()
        elif str(lesson.id) in guest_subs:
            submission = guest_subs[str(lesson.id)]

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
    lesson = get_object_or_404(CodingLesson, id=lesson_id, track__is_active=True)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        payload = request.POST

    submitted_code = payload.get("code") or ""
    output_log = payload.get("output") or ""
    expected = (lesson.expected_output_contains or "").strip()

    if expected:
        passed = expected in output_log
    else:
        passed = bool(output_log.strip()) and not output_log.lstrip().startswith("Error:")

    updated_label = "Just now"
    if request.user.is_authenticated:
        submission, _ = CodeSubmission.objects.update_or_create(
            user=request.user,
            lesson=lesson,
            defaults={
                "submitted_code": submitted_code,
                "output_log": output_log,
                "passed": passed,
            },
        )
        updated_label = submission.updated_at.strftime("%Y-%m-%d %H:%M")
    else:
        guest_subs = _get_guest_submissions(request)
        guest_subs[str(lesson.id)] = {
            "submitted_code": submitted_code,
            "output_log": output_log,
            "passed": passed,
            "updated_at": updated_label,
        }
        request.session["smarttech_submissions"] = guest_subs
        request.session.modified = True

    feedback = (
        "Passed! Output matches the expected lesson check."
        if passed
        else (
            f'Saved attempt. Expected output to contain: "{expected}".'
            if expected
            else "Saved attempt."
        )
    )

    return JsonResponse(
        {
            "ok": True,
            "passed": passed,
            "feedback": feedback,
            "updated_at": updated_label,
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

from pathlib import Path
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import cache_control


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
        "scope": "/smarttech/",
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

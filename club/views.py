from decimal import Decimal
from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
)
from django.contrib.auth.decorators import (
    login_required,
    user_passes_test,
)
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from .forms import (
    ParentRegistrationForm,
    SchoolRegistrationForm,
    StudentRegistrationForm,
    TeacherRegistrationForm,
    UserLoginForm,
)
from .models import (
    AdminProfile,
    Book,
    Comment,
    Like,
    Marketer,
    ParentProfile,
    Post,
    SchoolProfile,
    Share,
    SmartTubeVideo,
    StudentProfile,
    TeacherProfile,
    User,
)


User = get_user_model()


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def redirect_after_login(user):
    """
    Redirect users according to their role.

    Currently all roles are directed to the home page,
    as requested. Individual dashboards can be enabled
    later without changing the login functions.
    """

    user_type = getattr(user, "user_type", None)

    if user_type in {
        "admin",
        "parent",
        "teacher",
        "school",
        "student",
        "banking_institution",
    }:
        return redirect("club:home")

    return redirect("club:home")


def get_user_profile(user):
    """
    Safely return the correct profile for the user.
    Checks normalized user_type first, then prioritizes SchoolProfile
    in the fallback chain before student/parent/teacher/admin profiles.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return None

    user_type = (getattr(user, "user_type", "") or "").strip().lower()

    if user_type == "school":
        return SchoolProfile.objects.filter(user=user).first()
    if user_type == "student":
        return StudentProfile.objects.filter(user=user).first()
    if user_type == "parent":
        return ParentProfile.objects.filter(user=user).first()
    if user_type == "teacher":
        return TeacherProfile.objects.filter(user=user).first()
    if user_type == "admin":
        return AdminProfile.objects.filter(user=user).first()

    return (
        SchoolProfile.objects.filter(user=user).first()
        or TeacherProfile.objects.filter(user=user).first()
        or ParentProfile.objects.filter(user=user).first()
        or StudentProfile.objects.filter(user=user).first()
        or AdminProfile.objects.filter(user=user).first()
    )

# ============================================================
# SMART KIDS AFRICA
# HOME / CONTENT / SOCIAL FEED / BOOKS / MARKETERS
# ============================================================

ROLE_FILTERS = [
    ("all", "All Portals"),
    ("student", "Students"),
    ("parent", "Parents"),
    ("teacher", "Teachers"),
    ("school", "Schools"),
    ("banking_institution", "Banking Institutions"),
]

MEDIA_FILTERS = [
    ("all", "All Posts"),
    ("media", "Photos & Videos"),
    ("video", "Videos"),
    ("image", "Images"),
    ("text", "Text & Notes"),
]

MONEY_TERMS = [
    {
        "term": "Compound Interest",
        "summary": "Earning interest on both your initial savings (principal) and the interest already added over time.",
        "tag": "Savings & Growth",
    },
    {
        "term": "Needs vs. Wants",
        "summary": "Prioritizing essentials like school supplies, food, and savings before discretionary treats or impulse buys.",
        "tag": "Budgeting",
    },
    {
        "term": "Treasury & Liquidity",
        "summary": "Managing cash flow and reserves so schools, families, and institutions stay resilient month to month.",
        "tag": "Institutional Finance",
    },
]

ROLE_ALIAS_MAP = {
    "all": "all",
    "student": "student",
    "students": "student",
    "school": "school",
    "schools": "school",
    "parent": "parent",
    "parents": "parent",
    "teacher": "teacher",
    "teachers": "teacher",
    "banking_institution": "banking_institution",
    "banking": "banking_institution",
    "bank": "banking_institution",
    "banks": "banking_institution",
    "admin": "admin",
}


def _role_matches_post(post, role_key):
    """Best-effort matching across user attributes/profiles without breaking if a field is absent."""
    if not role_key or role_key == "all":
        return True

    author = getattr(post, "author", None)
    text_blob = " ".join(
        str(part or "")
        for part in [
            getattr(post, "title", ""),
            getattr(post, "content", ""),
            getattr(author, "username", ""),
            getattr(author, "first_name", ""),
            getattr(author, "last_name", ""),
            getattr(author, "user_type", ""),
            getattr(author, "role", ""),
        ]
    ).lower()

    role_keywords = {
        "students": ["student", "pupil", "learner", "kid", "youth", "club"],
        "parents": ["parent", "mum", "mom", "dad", "guardian", "family", "home"],
        "teachers": ["teacher", "educator", "tutor", "mentor", "instructor", "coach"],
        "schools": ["school", "college", "academy", "high", "primary", "edena", "dora"],
        "banking": ["bank", "banking", "fintech", "treasury", "microfinance", "credit", "deposit", "institution"],
        "banking_institution": ["bank", "banking", "fintech", "treasury", "microfinance", "credit", "deposit", "institution"],
    }
    return any(word in text_blob for word in role_keywords.get(role_key, []))


def _author_matches_role(post, selected_role):
    if selected_role == "all":
        return True
    target_role = ROLE_ALIAS_MAP.get(selected_role, selected_role)
    author_role = (getattr(post.author, "user_type", None) or "").strip().lower()
    if not author_role and getattr(post.author, "is_superuser", False):
        author_role = "admin"
    if author_role == target_role:
        return True
    if target_role == "banking_institution":
        return _role_matches_post(post, "banking_institution")
    return False


def _get_filtered_posts_queryset(role: str, media: str, query: str):
    qs = Post.objects.select_related("author").order_by("-created_at", "-id")

    if role and role != "all":
        target_role = ROLE_ALIAS_MAP.get(role.strip().lower(), role.strip().lower())
        if target_role == "banking_institution":
            qs = qs.filter(
                Q(author__user_type__iexact="banking_institution")
                | Q(author__user_type__icontains="bank")
                | Q(title__icontains="bank")
                | Q(content__icontains="bank")
            )
        else:
            qs = qs.filter(author__user_type__iexact=target_role)

    if media and media != "all":
        if media == "image":
            qs = qs.exclude(image="")
        elif media == "video":
            qs = qs.exclude(video="")

    if query:
        qs = qs.filter(
            Q(title__icontains=query)
            | Q(content__icontains=query)
            | Q(author__username__icontains=query)
        )

    return qs

def home(request):
    """
    Hypermedia Clubhouse Main Page (Wikipedia reference modules + Facebook-style
    text, image, and video feed). Supports HTMX partial requests and 2-post pagination cleanly.
    """
    valid_role_keys = {key for key, _ in ROLE_FILTERS}
    raw_role = request.GET.get("role", "all").strip().lower()
    selected_role = raw_role if raw_role in valid_role_keys else "all"

    valid_media_keys = {key for key, _ in MEDIA_FILTERS}
    selected_media = request.GET.get("media", "all").strip().lower()
    if selected_media not in valid_media_keys:
        selected_media = "all"

    search_query = request.GET.get("q", "").strip()

    base_queryset = (
        Post.objects.select_related("author")
        .prefetch_related("likes", "comments", "comments__user", "shares")
        .order_by("-created_at", "-id")
    )

    if search_query:
        base_queryset = base_queryset.filter(
            Q(title__icontains=search_query)
            | Q(content__icontains=search_query)
            | Q(author__username__icontains=search_query)
        )

    all_posts_list = list(base_queryset)

    filtered_posts = []
    for post in all_posts_list:
        has_image = bool(getattr(post, "image", None))
        has_video = bool(getattr(post, "video", None))

        if selected_media == "media" and not (has_image or has_video):
            continue
        if selected_media == "video" and not has_video:
            continue
        if selected_media == "image" and not has_image:
            continue
        if selected_media == "text" and (has_image or has_video):
            continue

        if _author_matches_role(post, selected_role):
            filtered_posts.append(post)

    liked_post_ids = set()
    if request.user.is_authenticated:
        liked_post_ids = set(
            Like.objects.filter(user=request.user).values_list("post_id", flat=True)
        )

    featured_books = list(Book.objects.all().order_by("title")[:4])
    recent_members = list(
        User.objects.filter(is_active=True).order_by("-id")[:6]
    )
    smarttube_videos = _get_smarttube_videos()
    selected_video_id = (request.GET.get("video") or "").strip()
    featured_smarttube_video = next(
        (
            v for v in smarttube_videos
            if (selected_video_id and str(v.get("id") or "") == selected_video_id)
            or v.get("is_featured")
        ),
        smarttube_videos[0] if smarttube_videos else None,
    )
    lead_post = (
        filtered_posts[0]
        if filtered_posts
        else (all_posts_list[0] if all_posts_list else None)
    )
    term_index = len(all_posts_list) % len(MONEY_TERMS) if MONEY_TERMS else 0

    paginator = Paginator(filtered_posts, 3)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    context = {
        "posts": list(page_obj.object_list),
        "page_obj": page_obj,
        "all_posts_count": len(all_posts_list),
        "filtered_posts_count": len(filtered_posts),
        "lead_post": lead_post,
        "liked_post_ids": liked_post_ids,
        "role_filters": ROLE_FILTERS,
        "media_filters": MEDIA_FILTERS,
        "selected_role": selected_role,
        "selected_media": selected_media,
        "search_query": search_query,
        "featured_books": featured_books,
        "recent_members": recent_members,
        "smarttube_videos": smarttube_videos,
        "featured_smarttube_video": featured_smarttube_video,
        "money_of_day": MONEY_TERMS[term_index] if MONEY_TERMS else {},
        "money_terms": MONEY_TERMS,
    }

    if request.headers.get("HX-Request") == "true":
        return render(request, "club/partials/clubhouse_stream.html", context)

    return render(request, "club/home.html", context)

def _resolve_media_url(file_field, fallback_url, default_url=""):
    url = ""
    if file_field:
        try:
            url = (file_field.url or "").strip()
        except Exception:
            url = ""
    if not url:
        url = (fallback_url or "").strip() or default_url
    if url.startswith("http://res.cloudinary.com/"):
        url = "https://" + url[len("http://"):]
    return url
    

def clubhouse_stream(request):
    """
    HTMX partial endpoint for streaming filtered & 2-post-paginated clubhouse posts.
    """
    valid_role_keys = {key for key, _ in ROLE_FILTERS}
    raw_role = request.GET.get("role", "all").strip().lower()
    selected_role = raw_role if raw_role in valid_role_keys else "all"

    valid_media_keys = {key for key, _ in MEDIA_FILTERS}
    selected_media = request.GET.get("media", "all").strip().lower()
    if selected_media not in valid_media_keys:
        selected_media = "all"

    search_query = request.GET.get("q", "").strip()

    base_queryset = (
        Post.objects.select_related("author")
        .prefetch_related("likes", "comments", "comments__user", "shares")
        .order_by("-created_at", "-id")
    )

    if search_query:
        base_queryset = base_queryset.filter(
            Q(title__icontains=search_query)
            | Q(content__icontains=search_query)
            | Q(author__username__icontains=search_query)
        )

    filtered_posts = []
    for post in base_queryset:
        has_image = bool(getattr(post, "image", None))
        has_video = bool(getattr(post, "video", None))

        if selected_media == "media" and not (has_image or has_video):
            continue
        if selected_media == "video" and not has_video:
            continue
        if selected_media == "image" and not has_image:
            continue
        if selected_media == "text" and (has_image or has_video):
            continue

        if _author_matches_role(post, selected_role):
            filtered_posts.append(post)

    liked_post_ids = set()
    if request.user.is_authenticated:
        liked_post_ids = set(
            Like.objects.filter(user=request.user).values_list("post_id", flat=True)
        )

    paginator = Paginator(filtered_posts, 2)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    return render(
        request,
        "club/partials/clubhouse_stream.html",
        {
            "posts": list(page_obj.object_list),
            "page_obj": page_obj,
            "liked_post_ids": liked_post_ids,
            "role_filters": ROLE_FILTERS,
            "media_filters": MEDIA_FILTERS,
            "selected_role": selected_role,
            "selected_media": selected_media,
            "search_query": search_query,
        },
    )


# ============================================================
# ABOUT
# ============================================================

def about(request):
    return render(
        request,
        "club/about.html",
    )


# ============================================================
# CONTACT
# ============================================================

def contact_view(request):

    if request.method == "POST":

        # Keep this flexible because your actual contact form
        # fields were not included in the models.py supplied.

        name = request.POST.get("name", "").strip()
        email = request.POST.get("email", "").strip()
        subject = request.POST.get("subject", "").strip()
        message = request.POST.get("message", "").strip()

        if not name or not email or not message:

            messages.error(
                request,
                "Please complete all required contact fields.",
            )

        else:

            # Do not pretend to save the message to a model that
            # has not been supplied. This keeps the view safe.
            #
            # If your existing contact view sends email, keep that
            # existing email logic here.

            messages.success(
                request,
                "Thank you for contacting Smart Kids Africa.",
            )

            return redirect("club:contact")

    return render(
        request,
        "club/contact.html",
    )


# ============================================================
# CREATE NEW POST
# ============================================================

@login_required
def newpost(request):

    if request.method == "POST":

        title = request.POST.get("title", "").strip()
        content = request.POST.get("content", "").strip()

        image = request.FILES.get("image")
        video = request.FILES.get("video")

        if not title:
            messages.error(
                request,
                "Please enter a post title.",
            )

            return render(
                request,
                "club/newpost.html",
                {
                    "title": title,
                    "content": content,
                },
            )

        if not content and not image and not video:

            messages.error(
                request,
                "Please add some content, an image, or a video.",
            )

            return render(
                request,
                "club/newpost.html",
                {
                    "title": title,
                    "content": content,
                },
            )

        post = Post.objects.create(
            author=request.user,
            title=title,
            content=content,
            image=image,
            video=video,
            meta_description=(
                " ".join(content.split())[:155]
                if content
                else title[:155]
            ),
        )

        messages.success(
            request,
            "Your post was published successfully.",
        )

        return redirect(
            "club:post_detail",
            post_id=post.id,
        )

    return render(
        request,
        "club/newpost.html",
    )


# ============================================================
# MY POSTS
# ============================================================

@login_required
def mypost(request):

    posts = (
        Post.objects
        .filter(author=request.user)
        .select_related("author")
        .prefetch_related("likes", "comments", "shares")
        .order_by("-created_at")
    )

    return render(
        request,
        "club/mypost.html",
        {
            "posts": posts,
        },
    )


# ============================================================
# EDIT POST
# ============================================================

@login_required
def edit_post(request, post_id):

    post = get_object_or_404(
        Post,
        id=post_id,
    )

    if post.author != request.user and not (
        request.user.is_superuser
        or getattr(request.user, "is_staff", False)
        or getattr(request.user, "user_type", None) == "admin"
    ):

        messages.error(
            request,
            "You do not have permission to edit this post.",
        )

        return redirect(
            "club:post_detail",
            post_id=post.id,
        )

    if request.method == "POST":

        title = request.POST.get(
            "title",
            post.title,
        ).strip()

        content = request.POST.get(
            "content",
            post.content,
        ).strip()

        if not title:

            messages.error(
                request,
                "Post title cannot be empty.",
            )

            return render(
                request,
                "club/edit_post.html",
                {
                    "post": post,
                },
            )

        post.title = title
        post.content = content

        # Only replace the existing image when a new one
        # has actually been uploaded.
        new_image = request.FILES.get("image")

        if new_image:
            post.image = new_image

        # Only replace video when a new video is uploaded.
        new_video = request.FILES.get("video")

        if new_video:
            post.video = new_video

        post.save()

        messages.success(
            request,
            "Post updated successfully.",
        )

        return redirect(
            "club:post_detail",
            post_id=post.id,
        )

    return render(
        request,
        "club/edit_post.html",
        {
            "post": post,
        },
    )


# ============================================================
# POST DETAIL
# ============================================================

def post_detail(request, post_id):

    post = get_object_or_404(
        Post.objects
        .select_related("author")
        .prefetch_related("likes", "comments", "shares"),
        id=post_id,
    )

    comments = post.comments.select_related(
        "user"
    ).order_by("-created_at")

    liked = False

    if request.user.is_authenticated:
        liked = Like.objects.filter(
            user=request.user,
            post=post,
        ).exists()

    return render(
        request,
        "club/post_detail.html",
        {
            "post": post,
            "comments": comments,
            "liked": liked,
        },
    )


# ============================================================
# BOOK DETAIL
# ============================================================

def book_detail(request, pk=None, slug=None):

    if slug is not None:

        book = get_object_or_404(
            Book,
            slug=slug,
        )

    else:

        book = get_object_or_404(
            Book,
            pk=pk,
        )

    return render(
        request,
        "club/book_detail.html",
        {
            "book": book,
        },
    )


# ============================================================
# CAREERS
# ============================================================

def careers(request):

    return render(
        request,
        "club/careers.html",
    )


# ============================================================
# FINANCE LITERACY
# ============================================================

def financeliteracy(request):

    return render(
        request,
        "club/financeliteracy.html",
    )


# ============================================================
# SAVINGS
# ============================================================

def savings(request):

    return render(
        request,
        "club/savings.html",
    )


# ============================================================
# INVESTMENT
# ============================================================

def investment(request):

    return render(
        request,
        "club/investment.html",
    )


# ============================================================
# STENCIL BOOKS
# ============================================================

def stencilbooks(request):

    books = Book.objects.all().order_by("title")

    return render(
        request,
        "club/stencilbooks.html",
        {
            "books": books,
        },
    )


# ============================================================
# DIGITAL ENTREPRENEURSHIP
# ============================================================

def digitalentrepreneurship(request):

    return render(
        request,
        "club/digitalentrepreneurship.html",
    )


# ============================================================
# CHARACTER BUILDING
# ============================================================

def characterbuilding(request):

    return render(
        request,
        "club/characterbuilding.html",
    )


# ============================================================
# DELETE POST
# ============================================================

@login_required
@require_POST
def delete_post(request, post_id):

    post = get_object_or_404(
        Post,
        id=post_id,
    )

    is_admin_user = (
        request.user.is_superuser
        or getattr(request.user, "is_staff", False)
        or getattr(request.user, "user_type", None) == "admin"
    )

    if post.author != request.user and not is_admin_user:

        messages.error(
            request,
            "You do not have permission to delete this post.",
        )

        return redirect(
            "club:post_detail",
            post_id=post.id,
        )

    post.delete()

    messages.success(
        request,
        "Post deleted successfully.",
    )

    return redirect(
        "club:home"
    )


# ============================================================
# INCREMENT POST VIEWS
# ============================================================

@require_POST
def increment_views(request, post_id):

    post = get_object_or_404(
        Post,
        id=post_id,
    )

    # Your current Post model does not contain a views field.
    # Therefore this endpoint safely returns the post information
    # without attempting to update a nonexistent database column.

    return JsonResponse(
        {
            "success": True,
            "post_id": post.id,
        }
    )


# ============================================================
# LIKE / UNLIKE POST
# ============================================================

@login_required
@require_POST
def like_post(request, post_id):

    post = get_object_or_404(
        Post,
        id=post_id,
    )

    like, created = Like.objects.get_or_create(
        user=request.user,
        post=post,
    )

    if created:

        liked = True

    else:

        like.delete()
        liked = False

    return JsonResponse(
        {
            "success": True,
            "liked": liked,
            "likes": post.likes.count(),
        }
    )


# ============================================================
# ADD COMMENT
# ============================================================

@login_required
@require_POST
def add_comment(request, post_id):

    post = get_object_or_404(
        Post,
        id=post_id,
    )

    text = request.POST.get(
        "text",
        request.POST.get(
            "comment",
            "",
        ),
    ).strip()

    if not text:

        return JsonResponse(
            {
                "success": False,
                "error": "Comment cannot be empty.",
            },
            status=400,
        )

    comment = Comment.objects.create(
        user=request.user,
        post=post,
        text=text,
    )

    return JsonResponse(
        {
            "success": True,
            "comment": {
                "id": comment.id,
                "text": comment.text,
                "username": comment.user.username,
                "created_at": comment.created_at.strftime(
                    "%Y-%m-%d %H:%M"
                ),
            },
            "comment_count": post.comments.count(),
        }
    )


# ============================================================
# SHARE POST
# ============================================================

@login_required
@require_POST
def share_post(request, post_id):

    post = get_object_or_404(
        Post,
        id=post_id,
    )

    platform = request.POST.get(
        "platform",
        "copy",
    ).lower()

    allowed_platforms = {
        "facebook",
        "x",
        "linkedin",
        "whatsapp",
        "copy",
    }

    if platform not in allowed_platforms:

        platform = "copy"

    try:

        share, created = Share.objects.get_or_create(
            user=request.user,
            post=post,
            share_type="external",
            shared_with=None,
            platform=platform,
        )

    except IntegrityError:

        share = Share.objects.filter(
            user=request.user,
            post=post,
            platform=platform,
        ).first()

        created = False

    post_url = request.build_absolute_uri(
        reverse(
            "club:post_detail",
            kwargs={
                "post_id": post.id,
            },
        )
    )

    return JsonResponse(
        {
            "success": True,
            "created": created,
            "share_url": post_url,
            "platform": platform,
            "shares": post.shares.count(),
        }
    )


# ============================================================
# RECORD SHARE
# ============================================================

@login_required
@require_POST
def record_share(request, post_id):

    post = get_object_or_404(
        Post,
        id=post_id,
    )

    platform = request.POST.get(
        "platform",
        "copy",
    ).lower()

    allowed_platforms = {
        "facebook",
        "x",
        "linkedin",
        "whatsapp",
        "copy",
    }

    if platform not in allowed_platforms:
        platform = "copy"

    share, created = Share.objects.get_or_create(
        user=request.user,
        post=post,
        share_type="external",
        shared_with=None,
        platform=platform,
    )

    return JsonResponse(
        {
            "success": True,
            "created": created,
            "platform": platform,
            "share_count": post.shares.count(),
        }
    )


# ============================================================
# GET POST SHARE URL
# ============================================================

def get_post_share_url(request, post_id):

    post = get_object_or_404(
        Post,
        id=post_id,
    )

    url = request.build_absolute_uri(
        reverse(
            "club:post_detail",
            kwargs={
                "post_id": post.id,
            },
        )
    )

    return JsonResponse(
        {
            "success": True,
            "url": url,
        }
    )


# ============================================================
# RECORD POST SHARE
# ============================================================

@login_required
@require_POST
def record_post_share(request, post_id):

    post = get_object_or_404(
        Post,
        id=post_id,
    )

    platform = request.POST.get(
        "platform",
        "copy",
    ).lower()

    allowed_platforms = {
        "facebook",
        "x",
        "linkedin",
        "whatsapp",
        "copy",
    }

    if platform not in allowed_platforms:
        platform = "copy"

    share, created = Share.objects.get_or_create(
        user=request.user,
        post=post,
        share_type="external",
        shared_with=None,
        platform=platform,
    )

    return JsonResponse(
        {
            "success": True,
            "created": created,
            "platform": platform,
            "share_count": post.shares.count(),
        }
    )


# ============================================================
# DELETE COMMENT
# ============================================================

@login_required
@require_POST
def delete_comment(request, comment_id):

    comment = get_object_or_404(
        Comment,
        id=comment_id,
    )

    is_admin_user = (
        request.user.is_superuser
        or getattr(request.user, "is_staff", False)
        or getattr(request.user, "user_type", None) == "admin"
    )

    if comment.user != request.user and not is_admin_user:

        return JsonResponse(
            {
                "success": False,
                "error": "You do not have permission to delete this comment.",
            },
            status=403,
        )

    post = comment.post

    comment.delete()

    return JsonResponse(
        {
            "success": True,
            "comment_count": post.comments.count(),
        }
    )


# ============================================================
# SEARCH USERS
# ============================================================

@login_required
def search_users(request):

    query = request.GET.get(
        "q",
        "",
    ).strip()

    users = User.objects.none()

    if query:

        users = (
            User.objects
            .filter(
                Q(username__icontains=query)
                | Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
            )
            .exclude(id=request.user.id)
            .order_by("username")[:50]
        )

    return render(
        request,
        "club/search_users.html",
        {
            "users": users,
            "query": query,
        },
    )


# ============================================================
# CART
# ============================================================
# Your supplied models.py does not contain a Cart or CartItem
# model. Therefore the cart is stored safely in the session.
#
# Session structure:
#
# {
#     "book_id": quantity
# }
#
# This avoids inventing database models that do not exist.
# ============================================================

def _get_cart(request):

    cart = request.session.get(
        "cart",
        {},
    )

    if not isinstance(cart, dict):
        cart = {}

    return cart


def _save_cart(request, cart):

    request.session["cart"] = cart
    request.session.modified = True


def cart_detail(request):

    cart = _get_cart(request)

    books = Book.objects.filter(
        id__in=[
            int(book_id)
            for book_id in cart.keys()
            if str(book_id).isdigit()
        ]
    )

    items = []
    total = Decimal("0.00")

    for book in books:

        quantity = int(
            cart.get(
                str(book.id),
                cart.get(
                    book.id,
                    1,
                ),
            )
        )
        if quantity < 1:
            continue

        unit_price = Decimal(str(getattr(book, "price", 0) or 0))
        subtotal = unit_price * quantity
        total += subtotal
        items.append(
            {
                "book": book,
                "quantity": quantity,
                "unit_price": unit_price,
                "subtotal": subtotal,
            }
        )

    return render(
        request,
        "club/cart_detail.html",
        {
            "items": items,
            "total": total,
        },
    )


# ============================================================
# SMARTTUBE HTMX PARTIALS
# ============================================================

def smarttube_list_partial(request):
    track = request.GET.get("track", "").strip()
    age = request.GET.get("age", "").strip()

    videos = SmartTubeVideo.objects.all()
    if track in {"finance", "coding"}:
        videos = videos.filter(track=track)
    if age in {"5-8", "9-12", "13-18"}:
        videos = videos.filter(age_bracket=age)

    return render(
        request,
        "club/partials/smarttube_shelf.html",
        {
            "videos": videos,
            "active_track": track,
            "active_age": age,
        },
    )


def smarttube_player_partial(request, video_id):
    video = get_object_or_404(SmartTubeVideo, pk=video_id)
    return render(
        request,
        "club/partials/smarttube_player.html",
        {"active_video": video},
    )

def admin_login(request):
    if request.user.is_authenticated and (
        request.user.is_staff
        or request.user.is_superuser
        or getattr(request.user, "user_type", None) == "admin"
    ):
        return redirect("admin:index")

    if request.method == "POST":
        identifier = (
            request.POST.get("username")
            or request.POST.get("email")
            or ""
        ).strip()
        password = request.POST.get("password") or ""
        next_url = (
            request.POST.get("next")
            or request.GET.get("next")
            or reverse("admin:index")
        )

        user = authenticate(request, username=identifier, password=password)
        if user is None and "@" in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                user = authenticate(
                    request,
                    username=getattr(matched_user, User.USERNAME_FIELD),
                    password=password,
                )

        if user is not None:
            if not user.is_active:
                messages.error(request, "This account is inactive.")
            elif not (
                user.is_staff
                or user.is_superuser
                or getattr(user, "user_type", None) == "admin"
            ):
                messages.error(
                    request,
                    "Please enter the correct username and password for a staff account.",
                )
            else:
                login(request, user)
                if next_url.startswith("/"):
                    return redirect(next_url)
                return redirect("admin:index")
        else:
            messages.error(
                request,
                "Please enter the correct username and password for a staff account. Note that both fields may be case-sensitive.",
            )

    return render(
        request,
        "club/admin_login.html",
        {"next": request.GET.get("next", reverse("admin:index"))},
    )
@login_required
def admin_dashboard(request):
    is_admin_user = (
        request.user.is_superuser
        or getattr(request.user, "is_staff", False)
        or getattr(request.user, "user_type", None) == "admin"
    )
    if not is_admin_user:
        messages.error(request, "You do not have permission to access the admin dashboard.")
        return redirect("club:home")

    return render(
        request,
        "club/admin_dashboard.html",
        {
            "total_posts": Post.objects.count(),
            "total_books": Book.objects.count(),
            "total_users": User.objects.count(),
            "total_smarttube_videos": SmartTubeVideo.objects.count(),
        },
    )

@login_required
def manage_users(request):
    is_admin_user = (
        request.user.is_superuser
        or getattr(request.user, "is_staff", False)
        or getattr(request.user, "user_type", None) == "admin"
    )
    if not is_admin_user:
        messages.error(request, "You do not have permission to manage users.")
        return redirect("club:home")

    query = request.GET.get("q", "").strip()
    users_qs = User.objects.all().order_by("-id")
    if query:
        users_qs = users_qs.filter(
            Q(username__icontains=query)
            | Q(email__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
        )

    return render(
        request,
        "club/manage_users.html",
        {
            "users": users_qs[:100],
            "query": query,
        },
    )

@login_required
def manage_posts(request):
    is_admin_user = (
        request.user.is_superuser
        or getattr(request.user, "is_staff", False)
        or getattr(request.user, "user_type", None) == "admin"
    )
    if not is_admin_user:
        messages.error(request, "You do not have permission to manage posts.")
        return redirect("club:home")

    query = request.GET.get("q", "").strip()
    posts_qs = Post.objects.select_related("author").order_by("-created_at", "-id")
    if query:
        posts_qs = posts_qs.filter(
            Q(title__icontains=query)
            | Q(content__icontains=query)
            | Q(author__username__icontains=query)
        )

    return render(
        request,
        "club/manage_posts.html",
        {
            "posts": posts_qs[:100],
            "query": query,
        },
    )
@login_required
def manage_schools(request):
    is_admin_user = (
        request.user.is_superuser
        or getattr(request.user, "is_staff", False)
        or getattr(request.user, "user_type", None) == "admin"
    )
    if not is_admin_user:
        messages.error(request, "You do not have permission to manage schools.")
        return redirect("club:home")

    query = request.GET.get("q", "").strip()
    schools_qs = SchoolProfile.objects.select_related("user").order_by("-id")
    if query:
        schools_qs = schools_qs.filter(
            Q(school_name__icontains=query)
            | Q(user__username__icontains=query)
            | Q(user__email__icontains=query)
        )

    return render(
        request,
        "club/manage_schools.html",
        {
            "schools": schools_qs[:100],
            "query": query,
        },
    )

@login_required
@require_POST
def delete_user(request, user_id):
    is_admin_user = (
        request.user.is_superuser
        or getattr(request.user, "is_staff", False)
        or getattr(request.user, "user_type", None) == "admin"
    )
    if not is_admin_user:
        messages.error(request, "You do not have permission to delete users.")
        return redirect("club:home")

    target_user = get_object_or_404(User, pk=user_id)
    if target_user.pk == request.user.pk:
        messages.error(request, "You cannot delete your own logged-in account.")
        return redirect("club:manage_users")

    target_user.delete()
    messages.success(request, f"User '{target_user.username}' deleted successfully.")
    return redirect("club:manage_users")
def studentregister(request):
    if request.method == "POST":
        form = StudentRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Student registration successful.")
            return redirect_after_login(user)
    else:
        form = StudentRegistrationForm()

    return render(
        request,
        "club/studentregister.html",
        {"form": form},
    )
def student_login(request):
    if request.user.is_authenticated:
        return redirect_after_login(request.user)

    if request.method == "POST":
        identifier = (
            request.POST.get("username")
            or request.POST.get("email")
            or ""
        ).strip()
        password = request.POST.get("password") or ""
        next_url = (
            request.POST.get("next")
            or request.GET.get("next")
            or ""
        ).strip()

        user = authenticate(request, username=identifier, password=password)
        if user is None and "@" in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                user = authenticate(
                    request,
                    username=getattr(matched_user, User.USERNAME_FIELD),
                    password=password,
                )

        if user is not None:
            if not user.is_active:
                messages.error(request, "This account is inactive.")
            else:
                login(request, user)
                if next_url.startswith("/"):
                    return redirect(next_url)
                return redirect_after_login(user)
        else:
            messages.error(
                request,
                "Invalid student login credentials.",
            )

    return render(
        request,
        "club/student_login.html",
        {"next": request.GET.get("next", "")},
    )
@login_required
def student_dashboard(request):
    profile = StudentProfile.objects.filter(user=request.user).first()
    recent_posts = (
        Post.objects.filter(author=request.user)
        .select_related("author")
        .order_by("-created_at", "-id")[:10]
    )

    return render(
        request,
        "club/student_dashboard.html",
        {
            "profile": profile,
            "recent_posts": recent_posts,
        },
    )
def parentregister(request):
    if request.method == "POST":
        form = ParentRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Parent registration successful.")
            return redirect_after_login(user)
    else:
        form = ParentRegistrationForm()

    return render(
        request,
        "club/parentregister.html",
        {"form": form},
    )
def parent_login(request):
    if request.user.is_authenticated:
        return redirect_after_login(request.user)

    if request.method == "POST":
        identifier = (
            request.POST.get("username")
            or request.POST.get("email")
            or ""
        ).strip()
        password = request.POST.get("password") or ""
        next_url = (
            request.POST.get("next")
            or request.GET.get("next")
            or ""
        ).strip()

        user = authenticate(request, username=identifier, password=password)
        if user is None and "@" in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                user = authenticate(
                    request,
                    username=getattr(matched_user, User.USERNAME_FIELD),
                    password=password,
                )

        if user is not None:
            if not user.is_active:
                messages.error(request, "This account is inactive.")
            else:
                login(request, user)
                if next_url.startswith("/"):
                    return redirect(next_url)
                return redirect_after_login(user)
        else:
            messages.error(
                request,
                "Invalid parent login credentials.",
            )

    return render(
        request,
        "club/parent_login.html",
        {"next": request.GET.get("next", "")},
    )
def teacherregister(request):
    if request.method == "POST":
        form = TeacherRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Teacher registration successful.")
            return redirect_after_login(user)
    else:
        form = TeacherRegistrationForm()

    return render(
        request,
        "club/teacherregister.html",
        {"form": form},
    )
def teacher_login(request):
    if request.user.is_authenticated:
        return redirect_after_login(request.user)

    if request.method == "POST":
        identifier = (
            request.POST.get("username")
            or request.POST.get("email")
            or ""
        ).strip()
        password = request.POST.get("password") or ""
        next_url = (
            request.POST.get("next")
            or request.GET.get("next")
            or ""
        ).strip()

        user = authenticate(request, username=identifier, password=password)
        if user is None and "@" in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                user = authenticate(
                    request,
                    username=getattr(matched_user, User.USERNAME_FIELD),
                    password=password,
                )

        if user is not None:
            if not user.is_active:
                messages.error(request, "This account is inactive.")
            else:
                login(request, user)
                if next_url.startswith("/"):
                    return redirect(next_url)
                return redirect_after_login(user)
        else:
            messages.error(
                request,
                "Invalid teacher login credentials.",
            )

    return render(
        request,
        "club/teacher_login.html",
        {"next": request.GET.get("next", "")},
    )
def schoolregister(request):
    if request.method == "POST":
        form = SchoolRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "School registration successful.")
            return redirect_after_login(user)
    else:
        form = SchoolRegistrationForm()

    return render(
        request,
        "club/schoolregister.html",
        {"form": form},
    )
def school_login(request):
    if request.user.is_authenticated:
        return redirect_after_login(request.user)

    if request.method == "POST":
        identifier = (
            request.POST.get("username")
            or request.POST.get("email")
            or ""
        ).strip()
        password = request.POST.get("password") or ""
        next_url = (
            request.POST.get("next")
            or request.GET.get("next")
            or ""
        ).strip()

        user = authenticate(request, username=identifier, password=password)
        if user is None and "@" in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                user = authenticate(
                    request,
                    username=getattr(matched_user, User.USERNAME_FIELD),
                    password=password,
                )

        if user is not None:
            if not user.is_active:
                messages.error(request, "This account is inactive.")
            else:
                login(request, user)
                if next_url.startswith("/"):
                    return redirect(next_url)
                return redirect_after_login(user)
        else:
            messages.error(
                request,
                "Invalid school login credentials.",
            )

    return render(
        request,
        "club/school_login.html",
        {"next": request.GET.get("next", "")},
    )
@login_required
def school_dashboard(request):
    school = SchoolProfile.objects.filter(user=request.user).first()
    recent_posts = (
        Post.objects.filter(author=request.user)
        .select_related("author")
        .order_by("-created_at", "-id")[:10]
    )

    return render(
        request,
        "club/school_dashboard.html",
        {
            "school": school,
            "recent_posts": recent_posts,
        },
    )
def banking_institution_register(request):
    if request.method == "POST":
        form = BankingInstitutionRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Banking institution registration successful.")
            return redirect_after_login(user)
    else:
        form = BankingInstitutionRegistrationForm()

    return render(
        request,
        "club/banking_institution_register.html",
        {"form": form},
    )
def banking_institution_login(request):
    if request.user.is_authenticated:
        return redirect_after_login(request.user)

    if request.method == "POST":
        identifier = (
            request.POST.get("username")
            or request.POST.get("email")
            or ""
        ).strip()
        password = request.POST.get("password") or ""
        next_url = (
            request.POST.get("next")
            or request.GET.get("next")
            or ""
        ).strip()

        user = authenticate(request, username=identifier, password=password)
        if user is None and "@" in identifier:
            matched_user = User.objects.filter(email__iexact=identifier).first()
            if matched_user:
                user = authenticate(
                    request,
                    username=getattr(matched_user, User.USERNAME_FIELD),
                    password=password,
                )

        if user is not None:
            if not user.is_active:
                messages.error(request, "This account is inactive.")
            else:
                login(request, user)
                if next_url.startswith("/"):
                    return redirect(next_url)
                return redirect_after_login(user)
        else:
            messages.error(
                request,
                "Invalid banking institution login credentials.",
            )

    return render(
        request,
        "club/banking_institution_login.html",
        {"next": request.GET.get("next", "")},
    )
@require_POST
def add_to_cart(request, item_id):
    cart = request.session.get("cart", {})
    key = str(item_id)
    try:
        qty = max(1, int(request.POST.get("quantity", 1)))
    except (TypeError, ValueError):
        qty = 1

    cart[key] = cart.get(key, 0) + qty
    request.session["cart"] = cart
    request.session.modified = True
    messages.success(request, "Added to cart.")

    next_url = (request.POST.get("next") or request.META.get("HTTP_REFERER") or "").strip()
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("club:home")


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("club:home")


@login_required
def marketer_list(request):
    is_admin_user = (
        request.user.is_superuser
        or getattr(request.user, "is_staff", False)
        or getattr(request.user, "user_type", None) == "admin"
    )
    if not is_admin_user:
        messages.error(request, "You do not have permission to view marketers.")
        return redirect("club:home")

    query = request.GET.get("q", "").strip()
    marketers_qs = User.objects.filter(user_type="marketer").order_by("-id")
    if query:
        marketers_qs = marketers_qs.filter(
            Q(username__icontains=query)
            | Q(email__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
        )

    return render(
        request,
        "club/marketer_list.html",
        {
            "marketers": marketers_qs[:100],
            "query": query,
        },
    )


def partner_application(request):
    if request.method == "POST":
        organization_name = request.POST.get("organization_name", "").strip()
        contact_name = request.POST.get("contact_name", "").strip()
        email = request.POST.get("email", "").strip()
        phone = request.POST.get("phone", "").strip()
        notes = request.POST.get("notes", "").strip()

        if not organization_name or not email:
            messages.error(request, "Organization name and email are required.")
        else:
            messages.success(
                request,
                f"Partner application received for {organization_name}.",
            )
            return redirect("club:home")

    return render(
        request,
        "club/partner_application.html",
        {},
    )


@login_required
def profile_view(request, username):
    target_user = get_object_or_404(User, username=username)
    posts = (
        Post.objects.filter(author=target_user)
        .select_related("author")
        .order_by("-created_at", "-id")[:20]
    )
    return render(
        request,
        "club/profile.html",
        {
            "profile_user": target_user,
            "posts": posts,
            "is_self": target_user.pk == request.user.pk,
        },
    )


@require_POST
def remove_from_cart(request, item_id):
    cart = request.session.get("cart", {})
    key = str(item_id)
    if key in cart:
        del cart[key]
        request.session["cart"] = cart
        request.session.modified = True
        messages.info(request, "Item removed from cart.")

    next_url = (request.POST.get("next") or request.META.get("HTTP_REFERER") or "").strip()
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("club:home")


def school_logout(request):
    logout(request)
    messages.info(request, "School account logged out.")
    return redirect("club:school_login")


@login_required
def self_profile_view(request):
    posts = (
        Post.objects.filter(author=request.user)
        .select_related("author")
        .order_by("-created_at", "-id")[:20]
    )
    return render(
        request,
        "club/profile.html",
        {
            "profile_user": request.user,
            "posts": posts,
            "is_self": True,
        },
    )


def signout(request):
    logout(request)
    messages.info(request, "Signed out successfully.")
    return redirect("club:home")


@require_POST
def update_cart(request, item_id):
    cart = request.session.get("cart", {})
    key = str(item_id)
    try:
        qty = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        qty = 1

    if qty <= 0:
        cart.pop(key, None)
        messages.info(request, "Item removed from cart.")
    else:
        cart[key] = qty
        messages.success(request, "Cart updated.")

    request.session["cart"] = cart
    request.session.modified = True

    next_url = (request.POST.get("next") or request.META.get("HTTP_REFERER") or "").strip()
    if next_url.startswith("/"):
        return redirect(next_url)
    return redirect("club:home")

from .models import SmartTubeVideo


SMARTTUBE_VIDEOS = [
    {
        "id": "money-habits-101",
        "title": "Smart Saving & Naira Budgets",
        "track": "Finance",
        "age_group": "8-12",
        "duration": "04:15",
        "video_url": "/static/video/smarttube_intro.mp4",
        "embed_url": "",
        "poster_url": "/static/image/finliteracy1.jpg",
    },
    {
        "id": "compounding-kids",
        "title": "How Compounding Grows Your Money",
        "track": "Investing",
        "age_group": "12-16",
        "duration": "05:30",
        "video_url": "/static/video/smarttube_intro.mp4",
        "embed_url": "",
        "poster_url": "/static/image/invest1.jpg",
    },
    {
        "id": "naira-budget-challenge",
        "title": "Weekly Allowance & Wants vs Needs",
        "track": "Finance",
        "age_group": "8-12",
        "duration": "03:45",
        "video_url": "/static/video/allowance_basics.mp4",
        "embed_url": "",
        "poster_url": "/static/image/smartkids_logo.jpeg",
    },
]


def _resolve_media_url(file_field, fallback_url, default_url=""):
    if file_field:
        try:
            url = file_field.url
            if url:
                return url
        except Exception:
            pass
    return (fallback_url or "").strip() or default_url


def _get_smarttube_videos():
    queryset = SmartTubeVideo.objects.filter(is_active=True).order_by(
        "sort_order", "-created_at", "-id"
    )
    videos = []
    for obj in queryset:
        resolved_video_url = _resolve_media_url(
            getattr(obj, "video_file", None),
            getattr(obj, "video_url", ""),
        )
        resolved_poster_url = _resolve_media_url(
            getattr(obj, "poster_image", None),
            getattr(obj, "poster_url", ""),
        )
        videos.append(
            {
                "id": obj.slug or str(obj.pk),
                "pk": obj.pk,
                "slug": obj.slug or str(obj.pk),
                "title": obj.title,
                "track": getattr(obj, "track", "") or "Finance",
                "age_group": getattr(obj, "age_group", "") or "8-12",
                "duration": getattr(obj, "duration", "") or "",
                "video_url": resolved_video_url,
                "embed_url": (getattr(obj, "embed_url", "") or "").strip(),
                "poster_url": resolved_poster_url,
                "is_featured": bool(getattr(obj, "is_featured", False)),
                "description": getattr(obj, "description", "") or "",
            }
        )
    return videos

def _smarttube_context(request):
    videos = _get_smarttube_videos()
    selected_id = (request.GET.get("video") or "").strip()
    active_video = next(
        (v for v in videos if str(v.get("id") or "") == selected_id),
        videos[0] if videos else None,
    )
    return {
        "featured_smarttube_video": active_video,
        "smarttube_videos": videos,
    }


def smarttube(request):
    videos = _get_smarttube_videos()

    available_tracks = []
    available_ages = []
    for v in videos:
        track = str(v.get("track") or "").strip()
        age = str(v.get("age_group") or "").strip()
        if track and track not in available_tracks:
            available_tracks.append(track)
        if age and age not in available_ages:
            available_ages.append(age)

    selected_id = (request.GET.get("video") or "").strip()
    selected_track = (request.GET.get("track") or "").strip()
    selected_age = (request.GET.get("age") or "").strip()
    search_query = (request.GET.get("q") or "").strip()
    q_lower = search_query.lower()

    filtered_videos = videos
    if selected_track:
        filtered_videos = [
            v for v in filtered_videos
            if str(v.get("track") or "").lower() == selected_track.lower()
        ]
    if selected_age:
        filtered_videos = [
            v for v in filtered_videos
            if str(v.get("age_group") or "").lower() == selected_age.lower()
        ]
    if q_lower:
        filtered_videos = [
            v for v in filtered_videos
            if q_lower in str(v.get("title") or "").lower()
            or q_lower in str(v.get("track") or "").lower()
            or q_lower in str(v.get("age_group") or "").lower()
        ]

    featured_video = next(
        (v for v in filtered_videos if str(v.get("id") or "") == selected_id),
        filtered_videos[0] if filtered_videos else None,
    )

    return render(
        request,
        "club/smarttube.html",
        {
            "featured_smarttube_video": featured_video,
            "smarttube_videos": filtered_videos,
            "all_smarttube_videos": videos,
            "available_tracks": available_tracks,
            "available_ages": available_ages,
            "active_track": selected_track,
            "active_age": selected_age,
            "search_query": search_query,
        },
    )

import csv
import io
import secrets
import string

from django.apps import apps
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import render

from .forms import SchoolBulkRegisterForm, StudentBulkOnboardForm

User = get_user_model()

VALID_LEVELS = {
    "nursery": "Nursery",
    "early years": "Nursery",
    "kg": "Nursery",
    "kindergarten": "Nursery",
    "primary": "Primary",
    "basic": "Primary",
    "jss": "JSS",
    "junior": "JSS",
    "junior secondary": "JSS",
    "sss": "SSS",
    "ss": "SSS",
    "senior": "SSS",
    "senior secondary": "SSS",
}
VALID_STREAMS = {"science", "arts", "commercial", "general"}
VALID_EXAMS = {"WAEC", "NECO", "GCE", "JAMB"}


def _make_password(length=10):
    chars = string.ascii_letters + string.digits
    return "".join(secrets.choice(chars) for _ in range(length))


def _get_model(app_label, model_name):
    try:
        return apps.get_model(app_label, model_name)
    except LookupError:
        return None


def _find_school_model():
    for app_label, model_name in [
        ("erp", "School"),
        ("club", "School"),
        ("cbt", "School"),
    ]:
        model = _get_model(app_label, model_name)
        if model is not None:
            return model
    return None


@login_required
def school_bulk_register_view(request):
    summary = None

    if request.method == "POST":
        form = SchoolBulkRegisterForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded = form.cleaned_data["csv_file"]
            fallback_state = (form.cleaned_data["default_state"] or "").strip()

            try:
                raw_text = uploaded.read().decode("utf-8-sig")
            except UnicodeDecodeError:
                messages.error(request, "Please upload a valid UTF-8 encoded CSV file.")
                return render(request, "club/school_bulk_register.html", {"form": form})

            reader = csv.DictReader(io.StringIO(raw_text))
            if not reader.fieldnames:
                messages.error(request, "The uploaded CSV file is empty or missing headers.")
                return render(request, "club/school_bulk_register.html", {"form": form})

            headers = {h.strip().lower(): h for h in reader.fieldnames if h}
            if "school_name" not in headers and "name" not in headers:
                messages.error(request, "CSV must include a 'school_name' (or 'name') column.")
                return render(request, "club/school_bulk_register.html", {"form": form})

            def get_col(row, *names):
                for name in names:
                    key = headers.get(name)
                    if key is not None and row.get(key) is not None:
                        val = str(row[key]).strip()
                        if val != "":
                            return val
                return ""

            school_model = _find_school_model()
            created_count = 0
            updated_count = 0
            total_rows = 0

            try:
                with transaction.atomic():
                    for row_num, row in enumerate(reader, start=2):
                        school_name = get_col(row, "school_name", "name")
                        if not school_name:
                            raise ValueError(f"Row {row_num} is missing a school name.")

                        school_code = get_col(row, "school_code", "code")
                        state = get_col(row, "state") or fallback_state
                        lga = get_col(row, "lga")
                        address = get_col(row, "address")
                        contact_email = get_col(row, "contact_email", "email")
                        contact_phone = get_col(row, "contact_phone", "phone")

                        school_group, group_created = Group.objects.get_or_create(
                            name=f"School: {school_name}"
                        )

                        if school_model is not None:
                            fields = {f.name for f in school_model._meta.fields}
                            lookup = {"name": school_name} if "name" in fields else {}
                            defaults = {}
                            if "code" in fields and school_code:
                                defaults["code"] = school_code
                            elif "school_code" in fields and school_code:
                                defaults["school_code"] = school_code
                            if "state" in fields and state:
                                defaults["state"] = state
                            if "lga" in fields and lga:
                                defaults["lga"] = lga
                            if "address" in fields and address:
                                defaults["address"] = address
                            if "email" in fields and contact_email:
                                defaults["email"] = contact_email
                            elif "contact_email" in fields and contact_email:
                                defaults["contact_email"] = contact_email
                            if "phone" in fields and contact_phone:
                                defaults["phone"] = contact_phone
                            elif "contact_phone" in fields and contact_phone:
                                defaults["contact_phone"] = contact_phone

                            if lookup:
                                _, obj_created = school_model.objects.get_or_create(
                                    **lookup, defaults=defaults
                                )
                                if obj_created:
                                    created_count += 1
                                else:
                                    updated_count += 1
                            else:
                                if group_created:
                                    created_count += 1
                                else:
                                    updated_count += 1
                        else:
                            if group_created:
                                created_count += 1
                            else:
                                updated_count += 1

                        total_rows += 1
            except ValueError as exc:
                messages.error(request, str(exc))
                return render(request, "club/school_bulk_register.html", {"form": form})

            summary = {
                "total": total_rows,
                "created": created_count,
                "updated": updated_count,
            }
            messages.success(
                request,
                f"Processed {total_rows} schools ({created_count} newly registered, {updated_count} updated).",
            )
    else:
        form = SchoolBulkRegisterForm()

    return render(request, "club/school_bulk_register.html", {"form": form, "summary": summary})


@login_required
def school_bulk_onboard_view(request):
    summary = None
    credentials_csv_content = None

    if request.method == "POST":
        form = StudentBulkOnboardForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded = form.cleaned_data["csv_file"]
            fallback_school = (form.cleaned_data["school_name"] or "").strip()
            default_password = (form.cleaned_data["default_password"] or "").strip()
            reset_existing = form.cleaned_data["reset_existing_passwords"]

            try:
                raw_text = uploaded.read().decode("utf-8-sig")
            except UnicodeDecodeError:
                messages.error(request, "Please upload a valid UTF-8 encoded CSV file.")
                return render(request, "club/school_bulk_onboard.html", {"form": form})

            reader = csv.DictReader(io.StringIO(raw_text))
            if not reader.fieldnames:
                messages.error(request, "The uploaded CSV file is empty or missing a header row.")
                return render(request, "club/school_bulk_onboard.html", {"form": form})

            headers = {h.strip().lower(): h for h in reader.fieldnames if h}
            if "username" not in headers and "student_id" not in headers and "admission_number" not in headers:
                messages.error(request, "CSV must include a 'username' (or 'student_id' / 'admission_number') column.")
                return render(request, "club/school_bulk_onboard.html", {"form": form})

            def get_col(row, *names):
                for name in names:
                    key = headers.get(name)
                    if key is not None and row.get(key) is not None:
                        val = str(row[key]).strip()
                        if val != "":
                            return val
                return ""

            students_group, _ = Group.objects.get_or_create(name="Students")
            exam_plan_model = _get_model("cbt", "ExamCategoryPlan")
            cbt_sub_model = _get_model("cbt", "CBTSubscription") or _get_model("cbt", "StudentSubscription")

            created_count = 0
            updated_count = 0
            output_rows = []

            try:
                with transaction.atomic():
                    for row_num, row in enumerate(reader, start=2):
                        username = get_col(row, "username", "student_id", "admission_number")
                        if not username:
                            raise ValueError(f"Row {row_num} is missing a student username.")

                        first_name = get_col(row, "first_name", "firstname")
                        last_name = get_col(row, "last_name", "lastname")
                        email = get_col(row, "email")
                        school_name = get_col(row, "school_name", "school") or fallback_school

                        raw_level = (get_col(row, "level", "school_level", "section") or "SSS").lower()
                        level = VALID_LEVELS.get(raw_level)
                        if not level:
                            raise ValueError(
                                f"Row {row_num}: unknown level '{raw_level}'. Use Nursery, Primary, JSS, or SSS."
                            )

                        class_name = get_col(row, "class_name", "class", "class_group", "grade")
                        stream = (get_col(row, "stream") or "general").lower()
                        if stream not in VALID_STREAMS:
                            stream = "general"

                        exam_body = (get_col(row, "exam_body", "exam") or "WAEC").upper()
                        if exam_body not in VALID_EXAMS:
                            exam_body = "WAEC"

                        row_password = get_col(row, "password")

                        user, created = User.objects.get_or_create(
                            username=username,
                            defaults={
                                "first_name": first_name,
                                "last_name": last_name,
                                "email": email,
                                "is_active": True,
                            },
                        )

                        issued_password = "(kept existing)"
                        if created:
                            pw = row_password or default_password or _make_password()
                            user.set_password(pw)
                            user.is_active = True
                            user.save()
                            created_count += 1
                            issued_password = pw
                        else:
                            if first_name:
                                user.first_name = first_name
                            if last_name:
                                user.last_name = last_name
                            if email:
                                user.email = email
                            user.is_active = True
                            if row_password:
                                user.set_password(row_password)
                                issued_password = row_password
                            elif reset_existing:
                                pw = default_password or _make_password()
                                user.set_password(pw)
                                issued_password = pw
                            user.save()
                            updated_count += 1

                        user.groups.add(students_group)
                        level_group, _ = Group.objects.get_or_create(name=level)
                        user.groups.add(level_group)

                        if class_name:
                            class_group, _ = Group.objects.get_or_create(name=f"{level} - {class_name}")
                            user.groups.add(class_group)

                        if school_name:
                            school_group, _ = Group.objects.get_or_create(name=f"School: {school_name}")
                            user.groups.add(school_group)

                        if cbt_sub_model is not None:
                            field_names = {f.name for f in cbt_sub_model._meta.fields}
                            if "user" in field_names:
                                defaults = {}
                                if "stream" in field_names:
                                    defaults["stream"] = stream
                                if "is_active" in field_names:
                                    defaults["is_active"] = True
                                sub, _ = cbt_sub_model.objects.get_or_create(user=user, defaults=defaults)
                                if "stream" in field_names and getattr(sub, "stream", None) != stream:
                                    setattr(sub, "stream", stream)
                                    sub.save()
                                if exam_plan_model is not None and hasattr(sub, "plans"):
                                    plan = exam_plan_model.objects.filter(exam_body=exam_body).first()
                                    if plan:
                                        sub.plans.add(plan)

                        output_rows.append(
                            {
                                "username": user.username,
                                "full_name": f"{user.first_name} {user.last_name}".strip(),
                                "password": issued_password,
                                "level": level,
                                "class_name": class_name,
                                "stream": stream,
                                "exam_body": exam_body,
                                "school_name": school_name,
                                "status": "created" if created else "updated",
                            }
                        )
            except ValueError as exc:
                messages.error(request, str(exc))
                return render(request, "club/school_bulk_onboard.html", {"form": form})

            csv_buffer = io.StringIO()
            fieldnames = [
                "username",
                "full_name",
                "password",
                "level",
                "class_name",
                "stream",
                "exam_body",
                "school_name",
                "status",
            ]
            writer = csv.DictWriter(csv_buffer, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(output_rows)
            credentials_csv_content = csv_buffer.getvalue()

            if request.POST.get("download_csv") == "1":
                response = HttpResponse(credentials_csv_content, content_type="text/csv; charset=utf-8")
                response["Content-Disposition"] = 'attachment; filename="onboarded_student_credentials.csv"'
                return response

            summary = {
                "total": len(output_rows),
                "created": created_count,
                "updated": updated_count,
            }
            messages.success(
                request,
                f"Onboarded {len(output_rows)} students ({created_count} new, {updated_count} updated) across Nursery–SSS3.",
            )
    else:
        form = StudentBulkOnboardForm()

    return render(
        request,
        "club/school_bulk_onboard.html",
        {
            "form": form,
            "summary": summary,
            "credentials_csv_content": credentials_csv_content,
        },
    )
@login_required
def download_sample_schools_csv_view(request):
    sample_content = (
        "school_name,school_code,state,lga,address,contact_email,contact_phone\n"
        "Bright Stars Academy,BSA-LAG-001,Lagos,Eti-Osa,\"3 Dele Osuntuyi Street, Ajah, Lagos\",admissions@brightstars.ng,+2348010000001\n"
        "Crown Heritage College,CHC-LAG-002,Lagos,Ikeja,\"14 Allen Avenue, Ikeja, Lagos\",info@crownheritage.ng,+2348010000002\n"
    )
    response = HttpResponse(sample_content, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="sample_schools_template.csv"'
    return response


@login_required
def download_sample_students_csv_view(request):
    sample_content = (
        "username,first_name,last_name,email,level,class_name,stream,exam_body,school_name,password\n"
        "BSA001,Zainab,Bello,zainab.bello@example.ng,Nursery,Nursery 2,general,,Bright Stars Academy,\n"
        "BSA002,Chinedu,Nwosu,chinedu.nwosu@example.ng,Primary,Primary 5,general,,Bright Stars Academy,\n"
        "BSA003,Femi,Ogunleye,femi.ogunleye@example.ng,JSS,JSS 2A,general,,Bright Stars Academy,\n"
        "BSA004,Halima,Musa,halima.musa@example.ng,SSS,SSS 2 Science,science,WAEC,Bright Stars Academy,Pass2026!\n"
    )
    response = HttpResponse(sample_content, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="sample_students_template.csv"'
    return response

import csv
import io
from django.contrib.auth import get_user_model
from django.db import transaction
from django.shortcuts import render

User = get_user_model()


def create_user_by_role(row):
    role = (row.get("role") or "").strip().lower()
    username = (row.get("username") or "").strip()
    email = (row.get("email") or "").strip()
    password = (row.get("password") or "").strip() or "SmartKids123!"
    full_name = (row.get("full_name") or "").strip()

    if role not in {"school", "student", "teacher", "parent"} or not username:
        return False, f"Skipped invalid row: {row}"

    user, created = User.objects.get_or_create(
        username=username,
        defaults={"email": email},
    )
    if created:
        user.set_password(password)

    if full_name and hasattr(user, "first_name") and not user.first_name:
        parts = full_name.split(" ", 1)
        user.first_name = parts[0]
        user.last_name = parts[1] if len(parts) > 1 else ""

    if hasattr(user, "user_type"):
        user.user_type = role
    user.save()

    # Attach role-specific models safely if they exist in your app
    school_name = (row.get("school_name") or "").strip()
    class_or_dept = (row.get("class_or_dept") or "").strip()
    ward_username = (row.get("ward_username") or "").strip()

    if role == "school":
        # Example: School.objects.get_or_create(name=school_name or full_name, defaults={"user": user})
        pass
    elif role == "teacher":
        # Example: TeacherProfile.objects.get_or_create(user=user, defaults={"department": class_or_dept})
        pass
    elif role == "parent":
        # Example: ParentProfile.objects.get_or_create(user=user)
        pass
    elif role == "student":
        # Example: StudentProfile.objects.get_or_create(user=user, defaults={"class_name": class_or_dept})
        pass

    return True, f"{'Created' if created else 'Updated'} {role}: {username}"


@transaction.atomic
def bulk_users_import(request):
    results = []
    if request.method == "POST" and request.FILES.get("csv_file"):
        decoded = request.FILES["csv_file"].read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(decoded))
        for row in reader:
            ok, msg = create_user_by_role(row)
            results.append((ok, msg))

    return render(request, "club/bulk_users_import.html", {"results": results})

import csv
import io
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import render

User = get_user_model()


def _can_run_bulk_import(user):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser or user.is_staff:
        return True
    return getattr(user, "user_type", "").lower() == "school"


def _get_model_safe(app_label, model_names):
    for name in model_names:
        try:
            return apps.get_model(app_label, name)
        except LookupError:
            continue
    return None


def _attach_profile(user, role, row):
    school_name = (row.get("school_name") or "").strip()
    phone = (row.get("phone") or "").strip()
    class_or_dept = (row.get("class_or_dept") or "").strip()
    ward_username = (row.get("ward_username") or "").strip()

    if phone and hasattr(user, "phone") and not user.phone:
        user.phone = phone
        user.save(update_fields=["phone"])

    SchoolModel = _get_model_safe("club", ["SchoolProfile", "School"])
    TeacherModel = _get_model_safe("club", ["TeacherProfile", "Teacher"])
    ParentModel = _get_model_safe("club", ["ParentProfile", "Parent"])
    StudentModel = _get_model_safe("club", ["StudentProfile", "Student"])

    if role == "school" and SchoolModel:
        defaults = {}
        if "name" in {f.name for f in SchoolModel._meta.fields}:
            defaults["name"] = school_name or user.get_full_name() or user.username
        if phone and "phone" in {f.name for f in SchoolModel._meta.fields}:
            defaults["phone"] = phone
        SchoolModel.objects.get_or_create(user=user, defaults=defaults)

    elif role == "teacher" and TeacherModel:
        defaults = {}
        if "department" in {f.name for f in TeacherModel._meta.fields} and class_or_dept:
            defaults["department"] = class_or_dept
        if school_name and "school_name" in {f.name for f in TeacherModel._meta.fields}:
            defaults["school_name"] = school_name
        TeacherModel.objects.get_or_create(user=user, defaults=defaults)

    elif role == "parent" and ParentModel:
        defaults = {}
        if phone and "phone" in {f.name for f in ParentModel._meta.fields}:
            defaults["phone"] = phone
        ParentModel.objects.get_or_create(user=user, defaults=defaults)

    elif role == "student" and StudentModel:
        defaults = {}
        for field_name in ("class_name", "grade", "student_class"):
            if field_name in {f.name for f in StudentModel._meta.fields} and class_or_dept:
                defaults[field_name] = class_or_dept
                break
        if school_name and "school_name" in {f.name for f in StudentModel._meta.fields}:
            defaults["school_name"] = school_name
        student_obj, _ = StudentModel.objects.get_or_create(user=user, defaults=defaults)

        if ward_username:
            parent_user = User.objects.filter(username=ward_username).first()
            if parent_user and "parent" in {f.name for f in StudentModel._meta.fields}:
                rel_field = StudentModel._meta.get_field("parent")
                if rel_field.remote_field and rel_field.remote_field.model == User:
                    student_obj.parent = parent_user
                    student_obj.save(update_fields=["parent"])


def create_user_by_role(row):
    role = (row.get("role") or "").strip().lower()
    username = (row.get("username") or "").strip()
    email = (row.get("email") or "").strip()
    password = (row.get("password") or "").strip() or "SmartKids123!"
    full_name = (row.get("full_name") or "").strip()

    if role not in {"school", "student", "teacher", "parent"} or not username:
        return False, f"Skipped invalid row: {row}"

    user, created = User.objects.get_or_create(
        username=username,
        defaults={"email": email},
    )
    if created:
        user.set_password(password)

    if full_name and hasattr(user, "first_name") and not user.first_name:
        parts = full_name.split(" ", 1)
        user.first_name = parts[0]
        user.last_name = parts[1] if len(parts) > 1 else ""

    if hasattr(user, "user_type"):
        user.user_type = role
    user.save()

    _attach_profile(user, role, row)
    return True, f"{'Created' if created else 'Updated'} {role}: {username}"


@login_required
@transaction.atomic
def bulk_users_import(request):
    if not _can_run_bulk_import(request.user):
        raise PermissionDenied("Only staff or school accounts can run bulk user imports.")

    results = []
    if request.method == "POST" and request.FILES.get("csv_file"):
        decoded = request.FILES["csv_file"].read().decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(decoded))
        for row in reader:
            ok, msg = create_user_by_role(row)
            results.append((ok, msg))

    return render(request, "club/bulk_users_import.html", {"results": results})
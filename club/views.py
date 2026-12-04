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
        "money_of_day": MONEY_TERMS[term_index] if MONEY_TERMS else {},
        "money_terms": MONEY_TERMS,
    }

    if request.headers.get("HX-Request") == "true":
        return render(request, "club/partials/clubhouse_stream.html", context)

    return render(request, "club/home.html", context)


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
            quantity = 1

        subtotal = book.rrp_price * quantity

        total += subtotal

        items.append(
            {
                "book": book,
                "quantity": quantity,
                "subtotal": subtotal,
            }
        )

    return render(
        request,
        "club/cart.html",
        {
            "cart": cart,
            "items": items,
            "cart_items": items,
            "total": total,
            "cart_total": total,
        },
    )


@require_POST
def add_to_cart(request, book_id):

    book = get_object_or_404(
        Book,
        id=book_id,
    )

    cart = _get_cart(request)

    key = str(book.id)

    try:
        quantity = int(
            request.POST.get(
                "quantity",
                1,
            )
        )

    except (TypeError, ValueError):
        quantity = 1

    quantity = max(
        1,
        quantity,
    )

    cart[key] = int(
        cart.get(
            key,
            0,
        )
    ) + quantity

    _save_cart(
        request,
        cart,
    )

    messages.success(
        request,
        f'"{book.title}" was added to your cart.',
    )

    return redirect(
        "club:cart"
    )


@require_POST
def update_cart(request, item_id):

    book = get_object_or_404(
        Book,
        id=item_id,
    )

    cart = _get_cart(request)

    key = str(book.id)

    try:
        quantity = int(
            request.POST.get(
                "quantity",
                1,
            )
        )

    except (TypeError, ValueError):
        quantity = 1

    if quantity <= 0:

        cart.pop(
            key,
            None,
        )

    else:

        cart[key] = quantity

    _save_cart(
        request,
        cart,
    )

    return redirect(
        "club:cart"
    )


@require_POST
def remove_from_cart(request, item_id):

    cart = _get_cart(request)

    key = str(item_id)

    cart.pop(
        key,
        None,
    )

    _save_cart(
        request,
        cart,
    )

    messages.success(
        request,
        "Item removed from your cart.",
    )

    return redirect(
        "club:cart"
    )


# ============================================================
# MARKETER LIST
# ============================================================

def marketer_list(request):

    marketers = Marketer.objects.filter(
        is_active=True
    ).order_by(
        "region",
        "name",
    )

    return render(
        request,
        "club/marketers.html",
        {
            "marketers": marketers,
        },
    )


# ============================================================
# PARTNER APPLICATION
# ============================================================

def partner_application(request):

    """
    The supplied models.py does not currently contain a
    PartnerApplication model.

    Therefore this view renders the application page and
    does not attempt to save data into a nonexistent model.
    """

    if request.method == "POST":

        messages.info(
            request,
            "Your partner application form has been received.",
        )

        return redirect(
            "club:partner_application"
        )

    return render(
        request,
        "club/partner_application.html",
    )

# ============================================================
# SHARED AUTH / ROLE HELPERS
# ============================================================

def _authenticate_user(request, username_or_email, password):
    """Authenticate by username first, then fall back to email if matched."""
    identifier = (username_or_email or "").strip()
    if not identifier or not password:
        return None

    user = authenticate(request, username=identifier, password=password)
    if user is not None:
        return user

    matched_user = User.objects.filter(
        Q(username__iexact=identifier) | Q(email__iexact=identifier)
    ).first()
    if matched_user:
        return authenticate(
            request,
            username=matched_user.username,
            password=password,
        )
    return None


def _role_login_view(
    request,
    *,
    expected_role: str,
    template_name: str,
    portal_label: str,
    register_url_name: str,
    allow_any_active_user: bool = False,
):
    """
    Shared handler for role-specific login views so each endpoint
    (student_login, teacher_login, school_login, parent_login,
    banking_institution_login, admin_login) renders its template cleanly
    and authenticates users without breaking existing flows.
    """
    form = UserLoginForm(request.POST or None)

    if request.method == "POST":
        username = (
            request.POST.get("username")
            or request.POST.get("login")
            or request.POST.get("email")
            or ""
        ).strip()
        password = request.POST.get("password") or ""

        user = _authenticate_user(request, username, password)
        if user is not None:
            if not user.is_active:
                messages.error(request, "This account is inactive.")
            elif not allow_any_active_user and expected_role:
                actual_role = (getattr(user, "user_type", "") or "").strip().lower()
                is_super = bool(getattr(user, "is_superuser", False))
                if actual_role and actual_role != expected_role and not is_super:
                    messages.warning(
                        request,
                        f"Signed in with a '{actual_role}' account on the {portal_label} portal.",
                    )
                login(request, user)
                return redirect_after_login(user)
            else:
                login(request, user)
                return redirect_after_login(user)
        else:
            messages.error(request, "Invalid username/email or password.")

    return render(
        request,
        template_name,
        {
            "form": form,
            "role": expected_role,
            "portal_label": portal_label,
            "register_url_name": register_url_name,
        },
    )


# ============================================================
# ROLE LOGIN VIEWS
# ============================================================

@ensure_csrf_cookie
def student_login(request):
    return _role_login_view(
        request,
        expected_role="student",
        template_name="club/student_login.html",
        portal_label="Student",
        register_url_name="club:studentregister",
    )


@ensure_csrf_cookie
def teacher_login(request):
    return _role_login_view(
        request,
        expected_role="teacher",
        template_name="club/teacher_login.html",
        portal_label="Teacher",
        register_url_name="club:teacherregister",
    )


@ensure_csrf_cookie
def school_login(request):
    return _role_login_view(
        request,
        expected_role="school",
        template_name="club/school_login.html",
        portal_label="School",
        register_url_name="club:schoolregister",
    )


@ensure_csrf_cookie
def parent_login(request):
    return _role_login_view(
        request,
        expected_role="parent",
        template_name="club/parent_login.html",
        portal_label="Parent",
        register_url_name="club:parentregister",
    )


@ensure_csrf_cookie
def banking_institution_login(request):
    return _role_login_view(
        request,
        expected_role="banking_institution",
        template_name="club/banking_institution_login.html",
        portal_label="Banking Institution",
        register_url_name="club:banking_institution_register",
    )


@ensure_csrf_cookie
def admin_login(request):
    return _role_login_view(
        request,
        expected_role="admin",
        template_name="club/admin_login.html",
        portal_label="Admin",
        register_url_name="club:partner_application",
        allow_any_active_user=True,
    )


# ============================================================
# ROLE REGISTRATION VIEWS
# ============================================================

def _assign_user_role(user, role_value: str):
    """Safely assign user_type if the User model defines that attribute."""
    if hasattr(user, "user_type"):
        user.user_type = role_value
        user.save(update_fields=["user_type"])


@ensure_csrf_cookie
@transaction.atomic
def studentregister(request):
    form = StudentRegistrationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        _assign_user_role(user, "student")
        user.save()
        if hasattr(form, "save_m2m"):
            form.save_m2m()
        StudentProfile.objects.get_or_create(user=user)
        login(request, user)
        messages.success(request, "Student account created successfully.")
        return redirect_after_login(user)

    return render(
        request,
        "club/studentregister.html",
        {"form": form, "role": "student"},
    )


@ensure_csrf_cookie
@transaction.atomic
def teacherregister(request):
    form = TeacherRegistrationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        _assign_user_role(user, "teacher")
        user.save()
        if hasattr(form, "save_m2m"):
            form.save_m2m()
        TeacherProfile.objects.get_or_create(user=user)
        login(request, user)
        messages.success(request, "Teacher account created successfully.")
        return redirect_after_login(user)

    return render(
        request,
        "club/teacherregister.html",
        {"form": form, "role": "teacher"},
    )


@ensure_csrf_cookie
@transaction.atomic
def schoolregister(request):
    form = SchoolRegistrationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        _assign_user_role(user, "school")
        user.save()
        if hasattr(form, "save_m2m"):
            form.save_m2m()
        SchoolProfile.objects.get_or_create(user=user)
        login(request, user)
        messages.success(request, "School account created successfully.")
        return redirect_after_login(user)

    return render(
        request,
        "club/schoolregister.html",
        {"form": form, "role": "school"},
    )


@ensure_csrf_cookie
@transaction.atomic
def parentregister(request):
    form = ParentRegistrationForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        _assign_user_role(user, "parent")
        user.save()
        if hasattr(form, "save_m2m"):
            form.save_m2m()
        ParentProfile.objects.get_or_create(user=user)
        login(request, user)
        messages.success(request, "Parent account created successfully.")
        return redirect_after_login(user)

    return render(
        request,
        "club/parentregister.html",
        {"form": form, "role": "parent"},
    )


@ensure_csrf_cookie
@transaction.atomic
def banking_institution_register(request):
    """
    Registers a banking institution account with user_type='banking_institution'.
    Reuses SchoolRegistrationForm if a dedicated BankingInstitutionRegistrationForm
    is not yet defined in club/forms.py.
    """
    FormClass = globals().get(
        "BankingInstitutionRegistrationForm",
        SchoolRegistrationForm,
    )
    form = FormClass(request.POST or None, request.FILES or None)

    if request.method == "POST" and form.is_valid():
        user = form.save(commit=False)
        _assign_user_role(user, "banking_institution")
        user.save()
        if hasattr(form, "save_m2m"):
            form.save_m2m()

        # Create a matching profile if a BankingInstitutionProfile model exists
        BankingProfileModel = globals().get("BankingInstitutionProfile")
        if BankingProfileModel is not None:
            BankingProfileModel.objects.get_or_create(user=user)

        login(request, user)
        messages.success(
            request,
            "Banking institution account created successfully.",
        )
        return redirect_after_login(user)

    return render(
        request,
        "club/banking_institution_register.html",
        {"form": form, "role": "banking_institution"},
    )


# ============================================================
# SIGN OUT & PROFILE VIEWS
# ============================================================

def signout(request):
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("club:home")


@login_required
def self_profile(request):
    profile = get_user_profile(request.user)
    user_posts = (
        Post.objects.filter(author=request.user)
        .select_related("author")
        .prefetch_related("likes", "comments", "shares")
        .order_by("-created_at", "-id")
    )
    return render(
        request,
        "club/self_profile.html",
        {
            "member": request.user,
            "profile": profile,
            "posts": user_posts,
        },
    )


def profile_view(request, username):
    member = get_object_or_404(User, username=username)
    profile = get_user_profile(member)
    member_posts = (
        Post.objects.filter(author=member)
        .select_related("author")
        .prefetch_related("likes", "comments", "shares")
        .order_by("-created_at", "-id")
    )
    return render(
        request,
        "club/profile_view.html",
        {
            "member": member,
            "profile": profile,
            "posts": member_posts,
        },
    )

def _is_staff_or_admin(user):
    return bool(
        user.is_authenticated
        and (
            user.is_superuser
            or getattr(user, "is_staff", False)
            or getattr(user, "user_type", None) == "admin"
        )
    )


@login_required
@user_passes_test(_is_staff_or_admin)
def admin_dashboard(request):
    return render(
        request,
        "club/admin_dashboard.html",
        {
            "total_users": User.objects.count(),
            "total_posts": Post.objects.count(),
            "total_books": Book.objects.count(),
        },
    )


@login_required
@user_passes_test(_is_staff_or_admin)
def manage_users(request):
    users = User.objects.order_by("-date_joined", "-id")[:100]
    return render(request, "club/manage_users.html", {"users": users})


@login_required
@user_passes_test(_is_staff_or_admin)
def manage_posts(request):
    posts = Post.objects.select_related("author").order_by("-created_at", "-id")[:100]
    return render(request, "club/manage_posts.html", {"posts": posts})


@login_required
@user_passes_test(_is_staff_or_admin)
def manage_schools(request):
    schools = User.objects.filter(user_type="school").order_by("username")
    return render(request, "club/manage_schools.html", {"schools": schools})


@login_required
@user_passes_test(_is_staff_or_admin)
@require_POST
def delete_user(request, user_id):
    target_user = get_object_or_404(User, id=user_id)
    if target_user == request.user:
        messages.error(request, "You cannot delete your own logged-in account.")
        return redirect("club:manage_users")
    target_user.delete()
    messages.success(request, "User deleted successfully.")
    return redirect("club:manage_users")


@login_required
def student_dashboard(request):
    posts = Post.objects.filter(author=request.user).order_by("-created_at", "-id")
    return render(request, "club/student_dashboard.html", {"posts": posts})


@login_required
def school_dashboard(request):
    posts = Post.objects.filter(author=request.user).order_by("-created_at", "-id")
    return render(request, "club/school_dashboard.html", {"posts": posts})


def school_logout(request):
    return signout(request)


def logout_view(request):
    return signout(request)


@login_required
def self_profile_view(request):
    return self_profile(request)
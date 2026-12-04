from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from django.db.models import Q

User = get_user_model()


class Command(BaseCommand):
    help = "Remove dummy test users, schools, and placeholder Clubhouse posts before school demos."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview records that would be deleted without deleting them.",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        test_patterns = Q(username__icontains="test") | Q(first_name__icontains="test") | Q(last_name__icontains="test")

        users_qs = User.objects.filter(test_patterns, is_superuser=False)
        self.stdout.write(f"Matched {users_qs.count()} non-superuser test accounts.")

        for u in users_qs:
            self.stdout.write(f"  - User: {u.username} ({u.email})")

        # Clean dummy posts if your Post/Feed model exists in club.models
        try:
            from club.models import Post
            posts_qs = Post.objects.filter(
                Q(content__icontains="test") | Q(title__icontains="test") | Q(author__in=users_qs)
            )
            self.stdout.write(f"Matched {posts_qs.count()} dummy Clubhouse posts.")
            if not dry_run:
                deleted_posts, _ = posts_qs.delete()
                self.stdout.write(self.style.SUCCESS(f"Deleted {deleted_posts} post records."))
        except ImportError:
            self.stdout.write("No Post model found in club.models; skipping feed cleanup.")

        if not dry_run:
            deleted_users, _ = users_qs.delete()
            self.stdout.write(self.style.SUCCESS(f"Deleted {deleted_users} test user records."))
        else:
            self.stdout.write(self.style.WARNING("Dry run complete. Run without --dry-run to apply."))
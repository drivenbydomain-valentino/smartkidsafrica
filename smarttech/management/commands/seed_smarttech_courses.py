from django.core.management.base import BaseCommand
from smarttech.models import CodingLesson, CourseTrack, SubscriptionPlan


CURRICULUM_TRACKS = [
    {
        "slug": "javascript-basic-to-intermediate",
        "title": "JavaScript: Basic to Intermediate + Real-World Projects",
        "language": "javascript",
        "level_tag": "Basic - Intermediate",
        "summary": "Free starter samples open to everyone; subscribe to unlock all basic-to-intermediate lessons and real-world projects.",
        "price_ngn": 5000,
        "school_price_ngn": 45000,
        "sort_order": 1,
        "lessons": [
            {
                "order": 1,
                "title": "1. [Free Sample] Variables & Console Output",
                "prompt": "Try variables and console.log() or write any JavaScript expression you want to test.",
                "starter_code": (
                    '// Free Sample - JS Lesson 1\n'
                    'const studentName = "Amina";\n'
                    'let city = "Lagos";\n\n'
                    'console.log(`${studentName} learning JavaScript in ${city}`);\n'
                ),
                "expected_output_contains": "learning JavaScript",
                "is_free_preview": True,
            },
            {
                "order": 2,
                "title": "2. [Free Sample] Numbers & Math Expressions",
                "prompt": "Calculate order totals or test your own arithmetic and string templates.",
                "starter_code": (
                    '// Free Sample - JS Lesson 2\n'
                    'const unitPrice = 1500;\n'
                    'const qty = 4;\n\n'
                    'console.log("Subtotal:", unitPrice * qty);\n'
                ),
                "expected_output_contains": "Subtotal: 6000",
                "is_free_preview": True,
            },
            {
                "order": 3,
                "title": "3. Conditionals & Grading Rules",
                "prompt": "Use if/else logic to classify scores into Distinction, Pass, or Retry.",
                "starter_code": (
                    '// Basic JS - Lesson 3\n'
                    'function classifyScore(score) {\n'
                    '  if (score >= 75) return "Distinction";\n'
                    '  if (score >= 50) return "Pass";\n'
                    '  return "Retry";\n'
                    '}\n\n'
                    'console.log("Status:", classifyScore(82));\n'
                ),
                "expected_output_contains": "Status: Distinction",
                "is_free_preview": False,
            },
            {
                "order": 4,
                "title": "4. Arrays, filter() & map()",
                "prompt": "Transform and filter lists of numbers cleanly with array methods.",
                "starter_code": (
                    '// Intermediate JS - Lesson 4\n'
                    'const prices = [1200, 4500, 800, 3000];\n'
                    'const highItems = prices.filter((p) => p >= 2000);\n\n'
                    'console.log("High items:", highItems);\n'
                ),
                "expected_output_contains": "High items:",
                "is_free_preview": False,
            },
            {
                "order": 5,
                "title": "5. Functions & Objects",
                "prompt": "Build reusable functions that return structured summary data.",
                "starter_code": (
                    '// Intermediate JS - Lesson 5\n'
                    'function buildReceipt(customer, amount) {\n'
                    '  return { customer, amount, currency: "NGN" };\n'
                    '}\n\n'
                    'console.log(buildReceipt("Chidi", 12500));\n'
                ),
                "expected_output_contains": "12500",
                "is_free_preview": False,
            },
            {
                "order": 6,
                "title": "6. [Subscriber Project] Market Cart & VAT Receipt Builder",
                "prompt": "Real-world project: compute item subtotals, discount/VAT, and print a complete store receipt.",
                "starter_code": (
                    '// Subscriber Real-World Project - Market Cart & Receipt\n'
                    'const cart = [\n'
                    '  { item: "Rice Bag (5kg)", price: 9500, qty: 2 },\n'
                    '  { item: "Cooking Oil (2L)", price: 4200, qty: 1 },\n'
                    '];\n\n'
                    'const grandTotal = cart.reduce((acc, row) => acc + row.price * row.qty, 0);\n'
                    'console.log("Cart items:", cart.length, "| Grand Total: NGN", grandTotal);\n'
                ),
                "expected_output_contains": "Grand Total: NGN 23200",
                "is_free_preview": False,
            },
        ],
    },
    {
        "slug": "python-basic-to-intermediate",
        "title": "Python: Basic to Intermediate + Real-World Projects",
        "language": "python",
        "level_tag": "Basic - Intermediate",
        "summary": "Free starter samples open to everyone; subscribe to unlock all basic-to-intermediate lessons and real-world projects.",
        "price_ngn": 7500,
        "school_price_ngn": 65000,
        "sort_order": 2,
        "lessons": [
            {
                "order": 1,
                "title": "1. [Free Sample] Variables & Print Output",
                "prompt": "Try f-strings and print() or write any Python code you want to experiment with.",
                "starter_code": (
                    '# Free Sample - Python Lesson 1\n'
                    'learner = "Zainab"\n'
                    'track = "Python"\n\n'
                    'print(f"{learner} is coding in {track}")\n'
                ),
                "expected_output_contains": "is coding in Python",
                "is_free_preview": True,
            },
            {
                "order": 2,
                "title": "2. [Free Sample] Lists & Loops",
                "prompt": "Loop through values, calculate totals, or test custom Python logic.",
                "starter_code": (
                    '# Free Sample - Python Lesson 2\n'
                    'marks = [15, 18, 20]\n'
                    'print("Sum:", sum(marks))\n'
                ),
                "expected_output_contains": "Sum: 53",
                "is_free_preview": True,
            },
            {
                "order": 3,
                "title": "3. Conditionals & Functions",
                "prompt": "Write functions with clear return values and conditional branches.",
                "starter_code": (
                    '# Basic Python - Lesson 3\n'
                    'def grade_label(score):\n'
                    '    if score >= 70:\n'
                    '        return "A"\n'
                    '    if score >= 50:\n'
                    '        return "B"\n'
                    '    return "C"\n\n'
                    'print("Grade:", grade_label(76))\n'
                ),
                "expected_output_contains": "Grade: A",
                "is_free_preview": False,
            },
            {
                "order": 4,
                "title": "4. Dictionaries & Counters",
                "prompt": "Use dictionaries to group and count records.",
                "starter_code": (
                    '# Intermediate Python - Lesson 4\n'
                    'orders = ["paid", "pending", "paid", "paid"]\n'
                    'summary = {}\n'
                    'for status in orders:\n'
                    '    summary[status] = summary.get(status, 0) + 1\n\n'
                    'print("Summary:", summary)\n'
                ),
                "expected_output_contains": "'paid': 3",
                "is_free_preview": False,
            },
            {
                "order": 5,
                "title": "5. List Comprehensions & Filtering",
                "prompt": "Filter and transform collections in concise Python expressions.",
                "starter_code": (
                    '# Intermediate Python - Lesson 5\n'
                    'scores = [45, 72, 88, 61, 94]\n'
                    'honors = [s for s in scores if s >= 75]\n\n'
                    'print("Honors:", honors)\n'
                ),
                "expected_output_contains": "[88, 94]",
                "is_free_preview": False,
            },
            {
                "order": 6,
                "title": "6. [Subscriber Project] Student Result & Attendance Analyzer",
                "prompt": "Real-world project: process student records, compute averages, and flag top performers.",
                "starter_code": (
                    '# Subscriber Real-World Project - Student Result Analyzer\n'
                    'students = [\n'
                    '    {"name": "Ada", "score": 88, "present_days": 19},\n'
                    '    {"name": "Tobi", "score": 64, "present_days": 16},\n'
                    '    {"name": "Ngozi", "score": 91, "present_days": 20},\n'
                    ']\n\n'
                    'avg_score = sum(s["score"] for s in students) / len(students)\n'
                    'top_students = [s["name"] for s in students if s["score"] >= 80]\n'
                    'print(f"Average: {avg_score:.1f} | Top: {top_students}")\n'
                ),
                "expected_output_contains": "Top: ['Ada', 'Ngozi']",
                "is_free_preview": False,
            },
        ],
    },
]

DEFAULT_PLANS = [
    {
        "code": "js-starter-pass",
        "name": "JavaScript Basic-to-Intermediate + Projects",
        "plan_kind": "student_monthly",
        "track_slug": "javascript-basic-to-intermediate",
        "price_ngn": 5000,
        "duration_days": 30,
        "seat_limit": 1,
        "description": "Unlocks all JS basic-to-intermediate lessons and subscriber real-world projects.",
    },
    {
        "code": "py-starter-pass",
        "name": "Python Basic-to-Intermediate + Projects",
        "plan_kind": "student_monthly",
        "track_slug": "python-basic-to-intermediate",
        "price_ngn": 7500,
        "duration_days": 30,
        "seat_limit": 1,
        "description": "Unlocks all Python basic-to-intermediate lessons and subscriber real-world projects.",
    },
    {
        "code": "all-access-term",
        "name": "All-Access JS + Python Term Pass",
        "plan_kind": "student_term",
        "track_slug": None,
        "price_ngn": 10000,
        "duration_days": 90,
        "seat_limit": 1,
        "description": "Full access to both JavaScript and Python tracks plus all real-world projects for 90 days.",
    },
    {
        "code": "school-lab-30",
        "name": "School Tech Lab License (Up to 30 Learners)",
        "plan_kind": "school_bundle",
        "track_slug": None,
        "price_ngn": 65000,
        "duration_days": 90,
        "seat_limit": 30,
        "description": "Classroom and club access across JS and Python tracks for up to 30 learners.",
    },
]


class Command(BaseCommand):
    help = "Seed free samples, basic-to-intermediate lessons, subscriber real-world projects, and plans"

    def handle(self, *args, **options):
        for item in CURRICULUM_TRACKS:
            lessons_data = item["lessons"]
            track, _ = CourseTrack.objects.update_or_create(
                slug=item["slug"],
                defaults={
                    "title": item["title"],
                    "language": item["language"],
                    "level_tag": item["level_tag"],
                    "summary": item["summary"],
                    "price_ngn": item["price_ngn"],
                    "school_price_ngn": item["school_price_ngn"],
                    "sort_order": item["sort_order"],
                    "is_active": True,
                },
            )
            for lesson_item in lessons_data:
                CodingLesson.objects.update_or_create(
                    track=track,
                    order=lesson_item["order"],
                    defaults={
                        "title": lesson_item["title"],
                        "prompt": lesson_item["prompt"],
                        "starter_code": lesson_item["starter_code"],
                        "expected_output_contains": lesson_item["expected_output_contains"],
                        "is_free_preview": lesson_item["is_free_preview"],
                    },
                )

        for plan_item in DEFAULT_PLANS:
            linked_track = (
                CourseTrack.objects.filter(slug=plan_item["track_slug"]).first()
                if plan_item["track_slug"]
                else None
            )
            SubscriptionPlan.objects.update_or_create(
                code=plan_item["code"],
                defaults={
                    "name": plan_item["name"],
                    "plan_kind": plan_item["plan_kind"],
                    "track": linked_track,
                    "price_ngn": plan_item["price_ngn"],
                    "duration_days": plan_item["duration_days"],
                    "seat_limit": plan_item["seat_limit"],
                    "description": plan_item["description"],
                    "is_active": True,
                },
            )

        self.stdout.write(
            self.style.SUCCESS(
                "Seeded SmartTech free samples, basic-to-intermediate lessons, projects, and subscription plans."
            )
        )
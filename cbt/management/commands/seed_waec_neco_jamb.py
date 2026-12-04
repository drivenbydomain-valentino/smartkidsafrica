from django.core.management.base import BaseCommand
from cbt.models import ExamPaper, Question


PAPERS = [
    {
        "title": "JAMB Use of English Practice 1",
        "exam_body": "JAMB",
        "subject": "Use of English",
        "duration_minutes": 20,
        "is_published": True,
        "questions": [
            (1, "Concord", "Neither the principal nor the teachers ___ aware of the timetable change.", "was", "were", "are", "have been", "B", "With neither...nor, the verb agrees with the nearer plural subject (teachers)."),
            (2, "Idioms", "The new policy hit the ground running. This means it ___.", "failed immediately", "started smoothly and energetically", "was postponed indefinitely", "caused widespread protests", "B", "To hit the ground running means to start with energy and immediate progress."),
            (3, "Lexis & Structure", "Choose the word closest in meaning to METICULOUS.", "Careless", "Thorough", "Rushed", "Vague", "B", "Meticulous means showing great attention to detail and thoroughness."),
        ],
    },
    {
        "title": "JAMB Biology Drill 1",
        "exam_body": "JAMB",
        "subject": "Biology",
        "duration_minutes": 20,
        "is_published": True,
        "questions": [
            (1, "Cell Biology", "Which organelle is primarily responsible for ATP synthesis in eukaryotic cells?", "Ribosome", "Mitochondrion", "Golgi apparatus", "Lysosome", "B", "Mitochondria generate most of the cell's ATP via cellular respiration."),
            (2, "Genetics", "In a monohybrid cross between two heterozygous tall pea plants (Tt x Tt), what fraction of offspring are expected to be homozygous recessive (tt)?", "1/4", "1/2", "3/4", "All", "A", "A Tt x Tt cross yields 1 TT : 2 Tt : 1 tt, so tt is 1/4."),
            (3, "Ecology", "Organisms that feed directly on producers in a food chain are called ___.", "Primary consumers", "Secondary consumers", "Decomposers", "Saprophytes", "A", "Herbivores/primary consumers eat autotrophic producers first."),
        ],
    },
    {
        "title": "WAEC General Mathematics Mock 1",
        "exam_body": "WAEC",
        "subject": "Mathematics",
        "duration_minutes": 25,
        "is_published": True,
        "questions": [
            (1, "Indices & Logarithms", "Simplify (8^(2/3)) * (2^-1).", "1", "2", "4", "1/2", "B", "8^(2/3) = 4, and 4 * (1/2) = 2."),
            (2, "Algebra", "If 3x - 5 = 16, find the value of 2x + 1.", "14", "15", "16", "17", "B", "3x = 21 => x = 7; 2(7) + 1 = 15."),
            (3, "Statistics", "Find the mean of 4, 8, 10, 14, and 14.", "8", "10", "12", "14", "B", "Sum is 50 divided by 5 numbers = 10."),
        ],
    },
    {
        "title": "WAEC Chemistry Mock 1",
        "exam_body": "WAEC",
        "subject": "Chemistry",
        "duration_minutes": 25,
        "is_published": True,
        "questions": [
            (1, "Mole Concept", "How many moles of oxygen atoms are present in 1 mole of CaCO3?", "1", "2", "3", "4", "C", "Each formula unit of CaCO3 contains 3 oxygen atoms."),
            (2, "Acids, Bases & Salts", "Which reagent is best used to test for the presence of carbonate ions (CO3^2-) in solution?", "Dilute hydrochloric acid", "Barium chloride only", "Silver nitrate only", "Sodium hydroxide", "A", "Dilute acid reacts with carbonates to release carbon dioxide gas (effervescence)."),
            (3, "Organic Chemistry", "What is the general formula for alkanes?", "CnH2n", "CnH2n+2", "CnH2n-2", "CnH2n+1OH", "B", "Saturated acyclic alkanes follow the formula CnH2n+2."),
        ],
    },
    {
        "title": "NECO Economics Mock 1",
        "exam_body": "NECO",
        "subject": "Economics",
        "duration_minutes": 20,
        "is_published": True,
        "questions": [
            (1, "Basic Economic Concepts", "Opportunity cost is best defined as ___.", "Money spent on a commodity", "The next best alternative forgone", "Total cost of production", "Market price minus subsidy", "B", "Opportunity cost is the value of the best alternative given up when making a choice."),
            (2, "Demand & Supply", "An increase in the price of a commodity, holding other factors constant, usually causes ___.", "Quantity demanded to fall", "Demand curve to shift right", "Supply to drop to zero", "Equilibrium price to fall", "A", "By the law of demand, higher price leads to a lower quantity demanded."),
            (3, "National Income", "Gross Domestic Product (GDP) measures the total value of final goods and services produced ___.", "Within a country's borders in a given period", "Only by citizens living abroad", "Excluding government spending", "At wholesale prices only", "A", "GDP tracks domestic output produced within a territory over a specific period."),
        ],
    },
    {
        "title": "NECO Government Mock 1",
        "exam_body": "NECO",
        "subject": "Government",
        "duration_minutes": 20,
        "is_published": True,
        "questions": [
            (1, "Constitutional Principles", "Separation of powers is intended primarily to ___.", "Concentrate authority in one office", "Prevent abuse of power and tyranny", "Eliminate judicial review", "Replace elections", "B", "Dividing legislative, executive, and judicial powers creates checks and balances."),
            (2, "Electoral Systems", "Universal adult suffrage grants the right to vote to ___.", "Property owners only", "Qualified adult citizens regardless of wealth or gender", "Civil servants only", "Registered party members", "B", "Universal adult suffrage extends voting rights to all eligible adult citizens."),
            (3, "Public Administration", "A key feature of the civil service is ___.", "Partisan political loyalty", "Anonymity, neutrality, and permanence", "Frequent turnover after elections", "Profit maximization", "B", "Career civil servants remain politically neutral, anonymous, and permanent across administrations."),
        ],
    },
]


class Command(BaseCommand):
    help = "Seed sample WAEC, NECO, and JAMB exam papers and questions for CBT testing."

    def handle(self, *args, **options):
        created_papers = 0
        for item in PAPERS:
            paper, created = ExamPaper.objects.get_or_create(
                title=item["title"],
                defaults={
                    "exam_body": item["exam_body"],
                    "subject": item["subject"],
                    "duration_minutes": item["duration_minutes"],
                    "is_published": item["is_published"],
                },
            )
            if created:
                created_papers += 1
            elif not paper.is_published:
                paper.is_published = True
                paper.save(update_fields=["is_published"])

            for order, topic, prompt, a, b, c, d, correct, explanation in item["questions"]:
                Question.objects.update_or_create(
                    paper=paper,
                    order=order,
                    defaults={
                        "topic": topic,
                        "prompt": prompt,
                        "option_a": a,
                        "option_b": b,
                        "option_c": c,
                        "option_d": d,
                        "correct_option": correct,
                        "explanation": explanation,
                    },
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. {created_papers} new paper(s) created; total published papers: {ExamPaper.objects.filter(is_published=True).count()}."
            )
        )
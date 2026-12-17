"""What to work on next. Pure Python: every recommendation names the fact it rests on."""

from dataclasses import dataclass

CRITERION_TITLES = {
    "fluency_coherence": "Fluency and coherence",
    "lexical_resource": "Lexical resource",
    "grammar_range_accuracy": "Grammatical range and accuracy",
}
CRITERION_PATHS = {
    "fluency_coherence": "/app/tutor",
    "lexical_resource": "/app/vocabulary",
    "grammar_range_accuracy": "/app/grammar",
}
MAX_RECOMMENDATIONS = 4
IDLE_DAYS = 3
SPREAD_NEEDED = 0.5  # a criterion must trail the best one by this much to be called weaker


@dataclass(frozen=True)
class Facts:
    latest_bands: dict[str, float]  # from the latest comparable mock test, assessed criteria only
    weak_pattern_label: str | None
    weak_pattern_count: int
    due_words: int
    days_since_practice: int | None  # None: never practised
    mock_tests_taken: int


@dataclass(frozen=True)
class Recommendation:
    kind: str
    title: str
    reason: str
    path: str
    estimated: bool  # True when the reason rests on an AI-estimated band


def recommend(facts: Facts) -> list[Recommendation]:
    out: list[Recommendation] = []

    if facts.days_since_practice is None:
        out.append(
            Recommendation(
                "start", "Start with a conversation", "You have not practised yet.", "/app/tutor", False
            )
        )
    elif facts.days_since_practice >= IDLE_DAYS:
        out.append(
            Recommendation(
                "return",
                "Pick it back up with a short session",
                f"Your last practice was {facts.days_since_practice} days ago.",
                "/app/practice",
                False,
            )
        )

    if len(facts.latest_bands) >= 2:
        weakest = min(facts.latest_bands, key=lambda c: (facts.latest_bands[c], c))
        best = max(facts.latest_bands.values())
        if best - facts.latest_bands[weakest] >= SPREAD_NEEDED:
            out.append(
                Recommendation(
                    "criterion",
                    f"Work on {CRITERION_TITLES[weakest].lower()}",
                    f"In your latest mock test this was your lowest estimated band "
                    f"({facts.latest_bands[weakest]:.1f}, against {best:.1f} for your best).",
                    CRITERION_PATHS[weakest],
                    True,
                )
            )

    if facts.weak_pattern_label and facts.weak_pattern_count >= 2:
        out.append(
            Recommendation(
                "grammar",
                f"Practise: {facts.weak_pattern_label.lower()}",
                f"You have made this kind of mistake {facts.weak_pattern_count} times.",
                "/app/grammar",
                False,
            )
        )

    if facts.due_words > 0:
        out.append(
            Recommendation(
                "vocabulary",
                "Review your words",
                f"{facts.due_words} {'word is' if facts.due_words == 1 else 'words are'} due.",
                "/app/vocabulary",
                False,
            )
        )

    if facts.mock_tests_taken == 0 and facts.days_since_practice is not None:
        out.append(
            Recommendation(
                "mock",
                "Take a mock test",
                "You have not taken one yet, so there is no estimate of your bands.",
                "/app/ielts",
                False,
            )
        )

    return out[:MAX_RECOMMENDATIONS]

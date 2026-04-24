"""Shared list of high-signal keywords.

Used by the scoring heuristic fallback AND the `highlight_keywords` caption
preset, so the same terms the LLM considers viral also get visual emphasis
on screen.
"""

VIRAL_KEYWORDS: frozenset[str] = frozenset(
    {
        # money / stakes
        "money", "dollars", "million", "millions", "billion", "rich", "broke",
        "debt", "paid", "paying", "cost", "free", "investment",
        # relationships
        "relationship", "love", "hate", "married", "divorce", "cheated",
        "ex", "friend", "family", "mom", "dad",
        # conflict / drama
        "fight", "argue", "shouted", "screamed", "angry", "furious",
        "betrayed", "lied", "liar",
        # surprise / emotion
        "shocked", "surprised", "amazing", "insane", "crazy", "unbelievable",
        "wild", "weird", "terrifying", "terrified",
        # stakes / regret
        "regret", "mistake", "failed", "lost", "died", "death", "afraid",
        "scared", "secret",
        # success
        "won", "winning", "success", "huge", "massive", "first",
    }
)


def is_keyword(word: str) -> bool:
    return word.strip(".,!?;:\"'()").lower() in VIRAL_KEYWORDS

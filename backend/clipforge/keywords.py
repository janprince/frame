"""High-signal vocabulary for the offline spiritual-teaching fallback."""

VIRAL_KEYWORDS: frozenset[str] = frozenset(
    {
        # Core Jan Cosmic teaching language
        "self", "realization", "self-realization", "consciousness", "awareness",
        "awake", "presence", "spirit", "soul", "divine", "god", "grace",
        "freedom", "liberation", "truth", "bliss", "stillness", "silence",
        "balance", "experience", "identity", "ego", "mind", "thought",
        # Universal human questions
        "suffering", "fear", "death", "desire", "attachment", "purpose",
        "meaning", "love", "compassion", "relationship", "loneliness",
        "surrender", "healing", "peace", "joy", "happiness",
        # Conscious living and service
        "service", "serve", "practice", "meditation", "breath", "inner",
        "outer", "manifest", "manifestation", "abundance", "success", "work",
    }
)


def is_keyword(word: str) -> bool:
    return word.strip(".,!?;:\"'()").lower() in VIRAL_KEYWORDS

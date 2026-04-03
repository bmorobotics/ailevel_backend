import re


def estimate_reading_time(text: str, wpm: int = 200) -> int:
    """Estimate reading time in minutes."""
    word_count = len(text.split())
    return max(1, round(word_count / wpm))


def truncate_text(text: str, max_chars: int = 200) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rsplit(" ", 1)[0] + "…"


def sanitize_html(text: str) -> str:
    """Strip basic HTML tags from text."""
    return re.sub(r"<[^>]+>", "", text).strip()


def word_count(text: str) -> int:
    return len(text.split())

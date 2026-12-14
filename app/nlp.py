"""Text comparison helpers shared by the AI modules."""
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .seed_data import ALIASES


def similarity(text_a: str, text_b: str) -> float:
    """TF-IDF cosine similarity of two texts, between 0.0 and 1.0."""
    if not text_a.strip() or not text_b.strip():
        return 0.0
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
    try:
        matrix = vectorizer.fit_transform([text_a, text_b])
    except ValueError:
        return 0.0
    return round(float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0]), 4)


def _tokens(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9+#. ]", " ", text.lower()).replace(".", " ") + " "


def has_skill(text: str, skill: str) -> bool:
    """True when the text names the skill or one of its aliases."""
    haystack = _tokens(text)
    needles = ALIASES.get(skill, [skill.lower()])
    return any(" " + needle + " " in haystack for needle in needles)


def split_skills(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[,;\n]", text) if part.strip()]


def keyword_coverage(answer: str, expected: str) -> tuple[float, list[str], list[str]]:
    """Return coverage 0..1 plus the matched and missing keywords."""
    haystack = _tokens(answer)
    keywords = [k.strip().lower() for k in expected.split(",") if k.strip()]
    matched = [k for k in keywords if " " + k + " " in haystack]
    missing = [k for k in keywords if k not in matched]
    coverage = len(matched) / len(keywords) if keywords else 0.0
    return coverage, matched, missing

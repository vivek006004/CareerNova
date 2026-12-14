"""Module 3: interview answer evaluation."""
from ..nlp import keyword_coverage, similarity


def evaluate(question: str, expected: str, answer: str) -> dict:
    coverage, matched, missing = keyword_coverage(answer, expected)
    meaning = similarity(answer, f"{question} {expected.replace(',', ' ')}")
    word_count = len(answer.split())

    score = round((0.65 * coverage + 0.35 * min(1.0, meaning * 2)) * 100, 1)
    if word_count < 8:
        score = min(score, 25.0)

    feedback = []
    if word_count < 15:
        feedback.append("Your answer is too short. Write at least two or three sentences.")
    if matched:
        feedback.append("You covered: " + ", ".join(matched) + ".")
    if missing:
        feedback.append("Add these points: " + ", ".join(missing) + ".")
    if score >= 70:
        feedback.append("Strong answer. Add one small example from your project to make it better.")
    elif score >= 40:
        feedback.append("The answer is partly correct. Add the missing points and say why they matter.")
    else:
        feedback.append("Read the core concept again, then answer with a definition and one example.")
    return {"score": score, "matched": matched, "missing": missing, "feedback": feedback}

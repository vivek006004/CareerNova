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


def build_report(items: list[dict]) -> dict:
    """Summary of a full mock interview from the evaluated answers."""
    scores = [item["score"] for item in items]
    overall = round(sum(scores) / len(scores), 1)
    strengths = [item["question"] for item in items if item["score"] >= 70]
    improvements = [
        {"question": item["question"], "score": item["score"], "missing": item.get("missing", [])}
        for item in items if item["score"] < 70
    ]
    missing_points = []
    for item in items:
        for point in item.get("missing", []):
            if point not in missing_points:
                missing_points.append(point)

    tips = []
    if missing_points:
        tips.append("Revise these points: " + ", ".join(missing_points[:8]) + ".")
    short = sum(1 for item in items if len(item.get("answer", "").split()) < 15)
    if short:
        tips.append(f"{short} of your answers were short. Use two or three sentences and add one example.")
    if improvements:
        tips.append("Practise the weak questions again and say the missing points out loud.")
    else:
        tips.append("Keep this level. Try a harder role or a longer answer.")

    if overall >= 80:
        verdict = "Excellent. You are ready for this interview."
    elif overall >= 60:
        verdict = "Good job. You are close. Fix the weak answers to score higher."
    elif overall >= 40:
        verdict = "Keep practising. Focus on the missing points in each answer."
    else:
        verdict = "Start with the basics. Read the core concepts, then try again."

    return {
        "total": len(items),
        "overall": overall,
        "verdict": verdict,
        "strengths": strengths,
        "improvements": improvements,
        "tips": tips,
    }

"""Module 4: aptitude scoring and weak-topic detection."""


def score_test(rows, answers: dict[int, int]) -> dict:
    """rows: question rows with answer_index; answers: question_id -> chosen index."""
    correct = 0
    topic_stats: dict[str, list[int]] = {}
    review = []
    for row in rows:
        given = answers.get(row["id"])
        topic = row["topic"]
        topic_stats.setdefault(topic, [0, 0])
        topic_stats[topic][1] += 1
        is_right = given == row["answer_index"]
        if is_right:
            correct += 1
            topic_stats[topic][0] += 1
        review.append({
            "question": row["question"],
            "topic": topic,
            "given": given,
            "correct": row["answer_index"],
            "is_right": is_right,
        })

    weak_topics = sorted(
        ({"topic": topic, "accuracy": round(100 * hit / total, 1)}
         for topic, (hit, total) in topic_stats.items() if hit / total < 0.6),
        key=lambda item: item["accuracy"],
    )
    total = len(rows)
    score = round(100 * correct / total, 1) if total else 0.0
    if score >= 75:
        level = "Strong"
    elif score >= 45:
        level = "Average"
    else:
        level = "Needs practice"
    return {
        "score": correct,
        "total": total,
        "percent": score,
        "level": level,
        "weak_topics": weak_topics,
        "review": review,
    }

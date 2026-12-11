"""Health quizzes (simplified, educational only; not a diagnosis)."""

QUIZZES = {
    "diabetes-risk": {
        "title": "Diabetes risk check",
        "intro": "A simplified self-check inspired by common risk factors. It is not a medical test.",
        "questions": [
            {"text": "Your age group", "options": [("Under 35", 0), ("35 to 49", 2), ("50 or above", 3)]},
            {"text": "Waist size (women: under 80 cm is low; men: under 90 cm is low)",
             "options": [("Low", 0), ("Medium", 1), ("High", 2)]},
            {"text": "How active are you?",
             "options": [("Exercise or physically active work most days", 0), ("Some activity a few days a week", 1), ("Mostly sitting", 2)]},
            {"text": "Family history of diabetes",
             "options": [("None", 0), ("One parent or sibling", 2), ("Both parents", 3)]},
            {"text": "How often do you eat sweets, sugary drinks or fried snacks?",
             "options": [("Rarely", 0), ("A few times a week", 1), ("Daily", 2)]},
        ],
        "bands": [
            (3, "Low risk", "Keep up healthy habits and get your blood sugar checked about once every 3 years."),
            (7, "Moderate risk", "Increase physical activity, cut down on sugar and consider a blood sugar test this year."),
            (99, "Higher risk", "Please book an appointment with a physician or endocrinologist for a blood sugar test."),
        ],
        "specialization": "Endocrinologist",
    },
    "stress-level": {
        "title": "Stress level check",
        "intro": "Think about the last month. A simplified check, not a diagnosis.",
        "questions": [
            {"text": "How often did you feel unable to control important things in your life?",
             "options": [("Never", 0), ("Sometimes", 1), ("Often", 2), ("Very often", 3)]},
            {"text": "How often did you feel nervous or stressed?",
             "options": [("Never", 0), ("Sometimes", 1), ("Often", 2), ("Very often", 3)]},
            {"text": "How often did you have trouble sleeping?",
             "options": [("Never", 0), ("Sometimes", 1), ("Often", 2), ("Very often", 3)]},
            {"text": "How often did you feel unable to cope with everything you had to do?",
             "options": [("Never", 0), ("Sometimes", 1), ("Often", 2), ("Very often", 3)]},
            {"text": "How often did you feel low or lose interest in things you usually enjoy?",
             "options": [("Never", 0), ("Sometimes", 1), ("Often", 2), ("Very often", 3)]},
        ],
        "bands": [
            (4, "Low stress", "Great. Keep up sleep, exercise and social time."),
            (9, "Moderate stress", "Try daily breathing exercises, regular breaks and talking to friends or family."),
            (99, "High stress", "Consider speaking to a counsellor or doctor. If you feel unsafe, call Tele-MANAS 14416 or emergency number 112."),
        ],
        "specialization": "Psychiatrist",
    },
}


def score_quiz(slug, answers):
    """answers: list of selected option indexes, one per question. Returns (score, max, label, advice)."""
    quiz = QUIZZES[slug]
    score, maximum = 0, 0
    for question, idx in zip(quiz["questions"], answers):
        score += question["options"][idx][1]
    for question in quiz["questions"]:
        maximum += max(score_ for _, score_ in question["options"])
    for limit, label, advice in quiz["bands"]:
        if score <= limit:
            return score, maximum, label, advice
    label, advice = quiz["bands"][-1][1:]
    return score, maximum, label, advice

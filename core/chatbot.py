"""Rule-based FAQ assistant (keyword matching, no external API)."""
from django.urls import reverse

# (keywords, reply, url name)
RULES = [
    (("book", "appointment", "slot", "schedule"),
     "To book: open Doctors, choose a doctor, pick a free slot and confirm. You will get an email and a QR pass.",
     "appointments:doctor_list"),
    (("cancel",),
     "Open My Appointments and press Cancel. If other patients are on the waitlist, the slot is offered to them.",
     "appointments:mine"),
    (("reschedule", "change", "postpone"),
     "Open My Appointments and press Reschedule to pick another free slot with the same doctor.",
     "appointments:mine"),
    (("waitlist", "waiting list", "full", "booked"),
     "If a slot is taken, press Join Waitlist. When it is cancelled you get a notification and the slot is held for you for 30 minutes.",
     "appointments:doctor_list"),
    (("urgent", "emergency booking", "priority"),
     "Use Urgent Booking: the system picks the earliest free slot and marks your appointment as priority.",
     "appointments:urgent"),
    (("symptom", "which doctor", "specialist", "specialization"),
     "Try the Symptom Checker. It suggests which type of doctor to see. It is not a diagnosis.",
     "appointments:symptom_checker"),
    (("qr", "check in", "checkin", "pass"),
     "Every appointment has a QR pass on its detail page. Show it at the hospital desk for quick check-in.",
     "appointments:mine"),
    (("queue", "wait time", "waiting time"),
     "On the day of your visit, your appointment page shows the live queue position and estimated waiting time.",
     "appointments:mine"),
    (("record", "prescription", "history", "report"),
     "Your visit notes and prescriptions are in Health Records, where you can also download a PDF summary.",
     "appointments:records"),
    (("family", "parent", "child", "mother", "father", "dependent"),
     "Add family members under Profile, then choose who the appointment is for while booking.",
     "accounts:profile"),
    (("review", "rating", "rate"),
     "After a completed visit, open the appointment and press Rate this doctor.",
     "appointments:mine"),
    (("reminder", "medicine", "water", "pill"),
     "Set daily medicine or water reminders under Reminders.",
     "awareness:reminders"),
    (("article", "awareness", "tip", "nutrition", "hygiene"),
     "Browse Articles or open My Feed for content picked for your age and interests.",
     "awareness:feed"),
    (("camp", "vaccination", "vaccine"),
     "See Health Camps for vaccination drives and free check-up camps near you.",
     "awareness:camps"),
    (("quiz", "risk", "stress", "diabetes"),
     "Take a short Health Quiz (diabetes risk or stress level). Results are guidance, not a diagnosis.",
     "awareness:quiz_list"),
    (("bmi", "calorie", "calculator"),
     "Open Health Tools for BMI, daily calorie and water-intake calculators.",
     "awareness:tools"),
    (("language", "kannada", "hindi", "english"),
     "Use the language menu in the top bar to switch between English, Kannada and Hindi.",
     "core:home"),
    (("first aid", "burn", "choking", "bleeding", "ambulance", "helpline"),
     "Open Emergency & First Aid for helpline numbers and step-by-step first-aid guides. In an emergency call 112.",
     "core:emergency"),
    (("doctor register", "join as doctor", "i am a doctor", "doctor account"),
     "Doctors can register from the Register menu. An admin verifies the licence before the profile goes live.",
     "accounts:register_doctor"),
    (("password", "login", "log in", "sign in"),
     "Use Login at the top right. New here? Choose Register to create a patient account.",
     "accounts:login"),
]

DEFAULT_REPLY = ("I can help with booking, cancelling, rescheduling, waitlists, records, reminders and health tips. "
                 "Try asking 'how do I book an appointment?'")


def answer(text):
    t = (text or "").lower()
    best, best_score = None, 0
    for keywords, reply, url_name in RULES:
        score = sum(1 for k in keywords if k in t)
        if score > best_score:
            best, best_score = (reply, url_name), score
    if not best:
        return {"reply": DEFAULT_REPLY, "link": ""}
    return {"reply": best[0], "link": reverse(best[1])}

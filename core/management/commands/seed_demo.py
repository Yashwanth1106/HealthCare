"""Create demo data: specializations, doctors, patient, slots, articles, events, myths, camps."""
from datetime import date, time, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User
from appointments.models import DoctorProfile, Specialization
from appointments.services import generate_slots
from awareness.models import HealthArticle, HealthCamp, HealthEvent, Myth
from appointments.models import Cluster, HistoryEntry, Vitals, CampRequest

SPECIALIZATIONS = [
    ("General Physician", "Fever, infections and general health",
     "fever, cold, cough, headache, body pain, weakness, fatigue, sore throat, vomiting, diarrhoea, infection"),
    ("Cardiologist", "Heart and blood pressure",
     "chest pain, palpitations, high blood pressure, breathlessness, heart, dizziness, swelling in legs"),
    ("Dermatologist", "Skin, hair and nails",
     "rash, itching, acne, pimples, skin, hair fall, dandruff, allergy, eczema, fungal"),
    ("Orthopedic", "Bones and joints",
     "joint pain, knee pain, back pain, fracture, sprain, neck pain, shoulder pain, arthritis, bone"),
    ("Pediatrician", "Children's health",
     "child fever, baby, infant, toddler, vaccination, child cough, growth, kids"),
    ("Gynecologist", "Women's health and pregnancy",
     "pregnancy, periods, menstrual, irregular periods, pcos, white discharge, pelvic pain"),
    ("ENT Specialist", "Ear, nose and throat",
     "ear pain, hearing, sinus, blocked nose, tonsils, throat pain, nose bleed, snoring"),
    ("Endocrinologist", "Diabetes and hormones",
     "diabetes, high sugar, thyroid, weight gain, hormone, excessive thirst, frequent urination"),
    ("Psychiatrist", "Mental wellness",
     "anxiety, depression, stress, low mood, panic, insomnia, sleep problem, overthinking"),
    ("Gastroenterologist", "Stomach and digestion",
     "stomach pain, acidity, gas, constipation, ulcer, bloating, indigestion, liver, jaundice"),
]

DOCTORS = [
    ("dr_meera", "Meera", "Nair", "General Physician", 12, "MBBS, MD", "KMC-10234", 400),
    ("dr_arjun", "Arjun", "Rao", "Cardiologist", 18, "MBBS, DM Cardiology", "KMC-20451", 900),
    ("dr_sneha", "Sneha", "Kulkarni", "Dermatologist", 9, "MBBS, MD Dermatology", "KMC-31876", 600),
    ("dr_imran", "Imran", "Khan", "Orthopedic", 15, "MBBS, MS Ortho", "KMC-44120", 700),
    ("dr_kavya", "Kavya", "Shetty", "Pediatrician", 8, "MBBS, DCH", "KMC-55091", 500),
]

ARTICLES = [
    ("Eating a balanced plate", "nutrition", "all",
     "A balanced plate has half vegetables and fruit, a quarter whole grains such as millets, brown rice or whole wheat, "
     "and a quarter protein such as dal, eggs, fish, paneer or sprouts. Limit fried food, sweets and sugary drinks. "
     "Drink water through the day. Small, steady changes are easier to keep than strict diets."),
    ("Hand hygiene: 20 seconds that protect you", "hygiene", "all",
     "Wash hands with soap and water for at least 20 seconds: before eating or cooking, after using the toilet, after coughing "
     "or sneezing, and after touching public surfaces. Rub palms, backs of hands, between fingers and under nails. "
     "Use an alcohol-based sanitiser when water is not available."),
    ("Preventing mosquito-borne diseases", "prevention", "all",
     "Dengue, malaria and chikungunya spread through mosquito bites. Do not let water stand in coolers, pots, tyres or "
     "roof tanks; empty and scrub them weekly. Use nets, repellents and full-sleeved clothes. See a doctor early if fever "
     "lasts more than two days, especially with severe body pain, rash or bleeding."),
    ("Move more, sit less", "fitness", "adult",
     "Adults benefit from at least 150 minutes of moderate activity each week, such as brisk walking, cycling or "
     "swimming, plus strength exercises twice a week. Break long sitting periods with a 3 to 5 minute walk every hour."),
    ("Know your numbers: blood pressure and sugar", "heart", "senior",
     "High blood pressure and high blood sugar often cause no symptoms. After 40, check blood pressure at least once a "
     "year and blood sugar as advised by your doctor. Reduce salt, stay active and take prescribed medicines regularly."),
    ("Healthy habits for school-age children", "lifestyle", "child",
     "Children need 9 to 11 hours of sleep, an hour of active play daily, limited screen time and meals with fruit and "
     "vegetables. Keep vaccinations on schedule and teach hand washing early."),
    ("Looking after your mind", "mental", "all",
     "Stress, low mood and poor sleep are common and treatable. Keep a regular routine, move your body, talk to people you "
     "trust and limit late-night screen use. If low mood lasts more than two weeks or affects daily life, speak to a doctor "
     "or counsellor. Tele-MANAS (14416) offers free mental health support in India."),
    ("Understanding diabetes early", "diabetes", "adult",
     "Type 2 diabetes is often preventable. Maintain a healthy weight, be active, choose whole grains and limit sugary "
     "food. Frequent urination, excessive thirst, tiredness and slow-healing wounds are warning signs; see a doctor for a "
     "blood sugar test."),
]

EVENTS = [
    ("World Cancer Day", 2, 4, "prevention"), ("International Women's Day", 3, 8, "lifestyle"),
    ("World TB Day", 3, 24, "prevention"), ("World Health Day", 4, 7, "lifestyle"),
    ("World Malaria Day", 4, 25, "prevention"), ("World No Tobacco Day", 5, 31, "prevention"),
    ("World Blood Donor Day", 6, 14, "lifestyle"), ("National Doctors' Day (India)", 7, 1, "lifestyle"),
    ("World Mental Health Day", 10, 10, "mental"), ("World Heart Day", 9, 29, "heart"),
    ("World Diabetes Day", 11, 14, "diabetes"), ("World AIDS Day", 12, 1, "prevention"),
    ("World Hand Hygiene Day", 5, 5, "hygiene"),
]

MYTHS = [
    ("You should drink eight glasses of water exactly, no matter what.",
     "Needs vary with body size, climate and activity. Drink enough that your urine is pale yellow.", "nutrition"),
    ("Cracking knuckles causes arthritis.",
     "Studies have not found a link between knuckle cracking and arthritis.", "fitness"),
    ("Antibiotics cure colds and flu.",
     "Antibiotics work against bacteria, not viruses. Taking them unnecessarily promotes resistance.", "prevention"),
    ("Diabetes is caused only by eating too much sugar.",
     "Type 2 diabetes involves weight, genetics, inactivity and overall diet, not sugar alone.", "diabetes"),
    ("Heart attacks always start with severe chest pain.",
     "Symptoms can be mild or include jaw or arm pain, sweating and breathlessness, especially in women and older adults.", "heart"),
    ("Mental health problems are a sign of weakness.",
     "They are medical conditions, common and treatable with support and, when needed, medicines or therapy.", "mental"),
]


class Command(BaseCommand):
    help = "Load demo data for HealthCare."

    def handle(self, *args, **options):
        specs = {}
        for name, desc, kw in SPECIALIZATIONS:
            specs[name], _ = Specialization.objects.update_or_create(name=name, defaults={"description": desc, "keywords": kw})

        admin, created = User.objects.get_or_create(username="admin", defaults={
            "is_staff": True, "is_superuser": True, "role": "admin", "email": "admin@example.com", "first_name": "Site", "last_name": "Admin"})
        if created:
            admin.set_password("Admin@12345")
            admin.save()

        today = timezone.localdate()
        for username, first, last, spec, exp, qual, lic, fees in DOCTORS:
            user, new = User.objects.get_or_create(username=username, defaults={
                "first_name": first, "last_name": last, "role": "doctor", "email": f"{username}@example.com"})
            if new:
                user.set_password("Doctor@12345")
                user.save()
            profile, _ = DoctorProfile.objects.get_or_create(user=user, defaults={
                "specialization": specs[spec], "experience_years": exp, "qualification": qual,
                "license_no": lic, "fees": fees, "status": "approved",
                "bio": f"{first} {last} has {exp} years of experience in {spec.lower()} care."})
            generate_slots(profile, today, today + timedelta(days=10), time(9, 0), time(13, 0), profile.consult_minutes, skip_weekends=True)

        # one doctor waiting for verification (to demo the admin workflow)
        pending, new = User.objects.get_or_create(username="dr_pending", defaults={
            "first_name": "Rohan", "last_name": "Das", "role": "doctor", "email": "dr_pending@example.com"})
        if new:
            pending.set_password("Doctor@12345")
            pending.save()
            DoctorProfile.objects.create(user=pending, specialization=specs["ENT Specialist"], experience_years=5,
                                         qualification="MBBS, MS ENT", license_no="KMC-99001", fees=500, status="pending")

        patient, new = User.objects.get_or_create(username="patient_demo", defaults={
            "first_name": "Asha", "last_name": "Kumar", "role": "patient", "email": "patient@example.com",
            "age": 34, "gender": "F", "blood_group": "B+", "interests": "nutrition,mental,diabetes"})
        if new:
            patient.set_password("Patient@12345")
            patient.save()

        for title, cat, age_group, content in ARTICLES:
            HealthArticle.objects.get_or_create(title=title, defaults={
                "summary": content[:140].rsplit(" ", 1)[0] + "...", "content": content, "category": cat,
                "age_group": age_group, "author": admin})
        for title, month, day, cat in EVENTS:
            HealthEvent.objects.get_or_create(title=title, defaults={
                "month": month, "day": day, "category": cat, "description": f"Observed every year on {day}/{month}."})
        for myth, fact, cat in MYTHS:
            Myth.objects.get_or_create(myth=myth, defaults={"fact": fact, "category": cat})
        for title, area, venue, offset in [
            ("Free diabetes and BP screening", "Jayanagar", "Community Hall, 4th Block", 5),
            ("Child vaccination drive", "Whitefield", "Primary Health Centre", 8),
            ("Eye check-up camp", "Rajajinagar", "Government School Ground", 12)]:
            HealthCamp.objects.get_or_create(title=title, defaults={
                "area": area, "venue": venue, "date": today + timedelta(days=offset),
                "start_time": time(10, 0), "description": "Open to all. Bring a photo ID.", "created_by": admin})

        # community clusters, a CSC operator and sample demand
        clusters = {}
        for name, district, villages in [
            ("Kanakapura Cluster", "Ramanagara", "Hosadoddi, Kodihalli, Chikkamaranahalli"),
            ("Hosur Cluster", "Hosur", "Attibele, Anekal Road, Sarjapur"),
        ]:
            clusters[name], _ = Cluster.objects.get_or_create(name=name, defaults={"district": district, "villages": villages})
        operator, new = User.objects.get_or_create(username="csc_operator", defaults={
            "first_name": "Ravi", "last_name": "Gowda", "role": "operator", "email": "csc@example.com",
            "cluster": clusters["Kanakapura Cluster"]})
        if new:
            operator.set_password("Operator@12345")
            operator.save()

        # sample history, allergy and readings for the demo patient (doctors see these only after care relationship)
        if not HistoryEntry.objects.filter(patient=patient).exists():
            HistoryEntry.objects.create(patient=patient, kind="allergy", title="Penicillin", detail="Rash", year=2019)
            HistoryEntry.objects.create(patient=patient, kind="condition", title="Hypertension", detail="On medicine", year=2022)
            HistoryEntry.objects.create(patient=patient, kind="medicine", title="Amlodipine 5 mg", detail="Once daily", year=2022)
            HistoryEntry.objects.create(patient=patient, kind="surgery", title="Appendectomy", year=2015, is_current=False)
            patient.cluster = clusters["Kanakapura Cluster"]
            patient.save(update_fields=["cluster"])
            for days_ago, sys_v, dia_v, sugar, weight in [(120, 148, 94, 132, 71.5), (80, 142, 90, 126, 71.0),
                                                          (40, 136, 86, 118, 70.2), (10, 130, 82, 112, 69.8)]:
                Vitals.objects.create(patient=patient, recorded_on=today - timedelta(days=days_ago), systolic=sys_v,
                                      diastolic=dia_v, sugar=sugar, weight=weight, recorded_by=patient)
            for i, spec in enumerate(["General Physician", "Cardiologist"]):
                from appointments.models import Specialization as _S
                CampRequest.objects.get_or_create(patient=patient, cluster=clusters["Kanakapura Cluster"],
                                                  specialization=_S.objects.get(name=spec))

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write("Admin:   admin / Admin@12345")
        self.stdout.write("Doctor:  dr_meera (also dr_arjun, dr_sneha, dr_imran, dr_kavya) / Doctor@12345")
        self.stdout.write("Pending doctor (for verification demo): dr_pending / Doctor@12345")
        self.stdout.write("Patient: patient_demo / Patient@12345")
        self.stdout.write("CSC operator: csc_operator / Operator@12345")

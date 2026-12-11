# Online Healthcare Appointment and Health Awareness System

Mini Project (BIS586), 5th Sem, Dept. of ISE, RNS Institute of Technology. Domain: **SDG 3 - Good Health and Well-Being**.

Stack: Python + Django (backend), HTML/CSS/JavaScript + Bootstrap (frontend), MySQL (SQLite by default for quick start), Chart.js, FullCalendar, ReportLab, openpyxl, qrcode.

> Full project details (introduction, objectives, features, database design, architecture, work split) are in `docs/HealthCare_Project_Details.pdf`.

## Quick start (Windows PowerShell)

1. Install Python 3.11 or 3.12 and open PowerShell in the project folder.
2. `python -m venv .venv`
3. `.venv\Scripts\Activate.ps1`
4. `pip install -r requirements.txt`
5. `python manage.py makemigrations accounts appointments awareness core`
6. `python manage.py migrate`
7. `python manage.py seed_demo`
8. `python manage.py runserver` (open http://127.0.0.1:8000)
9. In a second terminal run `python manage.py send_reminders --loop` (appointment, medicine and water reminders)

**Migrations for the new features:** `Bill`, `PrescriptionItem`, `HistoryEntry`, `Vitals`, `Cluster`, `SpecialistCamp`, `CampRequest`, a `CSC Operator` role and new fields on `User` and `Appointment` were added. Run the same `makemigrations accounts appointments awareness core` command as below.

**Important:** migration files are not included, so run `makemigrations` exactly as shown above (all four apps in one command) before `migrate`.

### Use MySQL (as in the synopsis)
1. Create the database: `CREATE DATABASE healthcare CHARACTER SET utf8mb4;`
2. `pip install -r requirements-mysql.txt`
3. Copy `.env.example` to `.env`, set `DB_ENGINE=mysql` and your `DB_USER` / `DB_PASSWORD`.
4. Run `makemigrations`, `migrate` and `seed_demo` again.

### Email
By default emails (confirmations, reminders) are printed in the terminal. Put your SMTP details in `.env` and set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` to send real emails.

## New in this version
| Feature | Where to try it |
|---|---|
| Bill per appointment (consultation fee + extras, payment status), PDF bill and receipt | Doctor: **Bill** button on dashboard. Patient: appointment page or **My Health > Bills & Prescriptions** |
| Prescription with medicine, dosage, frequency and duration, PDF download | Doctor: **Prescription** button. Patient: appointment page |
| Doctor patient profile: allergy banner, shared history, visits, timeline, vitals | Doctor: **My Patients** (only patients who have booked with you) |
| Medical history the patient controls (conditions, surgeries, allergies, medicines) | Patient: **My Health > Medical History**. Untick "Doctors can see this" to hide an item |
| Health insights: BP, sugar and weight charts, 7 days / 30 days / 3 months / 1 year, % change, trend flag | Patient: **My Health > Health Insights**; doctors see the same charts on the patient profile |
| Community demand: clusters request a specialist; admin is alerted at the threshold and schedules a camp with its own slots | Patient: **My Health > Community Camps**. Admin: **Community & Camps** |
| CSC operator portal: register a person without a phone, book with recorded consent, printable receipt, audit trail | Log in as `csc_operator`, then **CSC Portal** |

Doctors no longer see the doctor directory, symptom checker or health awareness menu; their menu is Dashboard, My Patients and Slots & Leave.

Camp threshold: set `COMMUNITY_CAMP_THRESHOLD` in `.env` (default 25).

**Privacy notes**
* Doctors see a patient's data only after the patient has booked with them.
* Patient-entered history items are shown to doctors only when "Doctors can see this" is ticked.
* A patient can hide visits with other doctors by setting `share_visit_history` to False (Django admin, User).
* Operator bookings share only name, phone, age and the reason with the doctor. Consent is required and saved with the booking. Operators cannot view medical records.
* Vitals entered by the patient or doctor are visible to doctors with a booking for that patient.

## Demo accounts (created by `seed_demo`)
| Role | Username | Password |
|---|---|---|
| Admin | admin | Admin@12345 |
| Doctors (approved) | dr_meera, dr_arjun, dr_sneha, dr_imran, dr_kavya | Doctor@12345 |
| Doctor (pending verification) | dr_pending | Doctor@12345 |
| Patient | patient_demo | Patient@12345 |
| CSC operator | csc_operator | Operator@12345 |

Change these passwords before any real deployment.

## Features and where they live

### Core
| Feature | Location |
|---|---|
| Registration and login with role-based access | accounts app; accounts/decorators.py (patient, doctor, admin) |
| Doctor directory with profiles, specialization, experience and timings | appointments views.doctor_list, doctor_detail |
| Real-time slot availability | TimeSlot model; doctor_detail.html |
| Book, reschedule and cancel appointments | services.book_slot, reschedule_appointment, cancel_appointment |
| Email confirmation and reminders | core/utils.notify; send_reminders command |
| Health awareness articles | awareness app (nutrition, hygiene, prevention, lifestyle and more) |
| Admin panel | Custom dashboard at /manage/ and Django admin at /admin/ |

### 31 unique features
| # | Feature | What it does | Where |
|---|---|---|---|
| 1 | Symptom-based specialist recommender | Patient types symptoms; keyword scoring suggests specializations and top doctors. Emergency warning terms show a 112 alert. Not a diagnosis. | appointments/services.py (recommend_specializations), views.symptom_checker |
| 2 | Smart waitlist | Join the waitlist on a booked slot. When it is cancelled the slot is held 30 min for the first patient, who is notified; unclaimed holds pass to the next person. | services.offer_to_waitlist, release_expired_holds; Waitlist model |
| 3 | Double-booking prevention | Booking runs in a transaction with a row lock on the slot, plus a unique constraint on active bookings per slot. | services.book_slot; Appointment Meta.constraints |
| 4 | Personalized health feed | Articles ranked by the patient's interests and age group, plus a daily health tip and a seasonal alert banner (monsoon dengue, heat, winter). | awareness/views.feed; awareness/data.py; context_processors.py |
| 5 | Multilingual support (English, Kannada, Hindi) | Django i18n with language switcher in the navbar. Navigation and key labels are translated; articles stay in English. | settings.py (LANGUAGES), locale/, scripts/build_translations.py |
| 6 | Digital health record timeline + PDF summary | Visit diagnosis, notes, prescription and an optional file attachment in one timeline; downloadable PDF summary. | appointments/views.records_timeline, records_pdf; MedicalRecord |
| 7 | QR-code appointment pass | Each appointment has a QR code. Doctor or admin scans it to open a check-in page and marks the patient as arrived. | views.qr_pass, views.checkin |
| 8 | Doctor and admin analytics dashboards | Appointments per day, peak hours, status mix, no-show rate and busiest doctors (Chart.js). | appointments/analytics.py; doctor_dashboard.html; admin_dashboard.html |
| 9 | Health tools | BMI, daily calorie estimate and water-intake calculators with disclaimers. | awareness/views.tools |
| 10 | Ratings and reviews | Patients rate completed visits; the doctor list can be sorted by rating. | Review model; views.review_create; doctor_list |
| 11 | Estimated waiting time | On the appointment day: patients ahead x average consultation minutes; priority patients are seen first. | services.queue_ahead, estimated_wait_minutes |
| 12 | Live queue tracker | Appointment page polls every 30 seconds and shows position, wait time and status. | views.queue_json; appointment_detail.html |
| 13 | Follow-up booking | When completing a visit the doctor can book a follow-up slot for the same patient. | views.complete; CompletionForm.follow_up_slot |
| 14 | Family accounts | One login manages parents, spouse and children; choose who the appointment is for. | accounts.models.Dependent; profile.html; book.html |
| 15 | Emergency priority booking | Picks the earliest free slot and flags the appointment as priority (seen first). | services.find_urgent_slot; views.urgent_book |
| 16 | Doctor leave handling | Marking leave blocks slots, flags affected appointments and notifies patients with a reschedule link. | services.apply_leave; views.doctor_leave |
| 17 | Disease awareness calendar | Year calendar of health days (World Heart Day etc.) linked to related articles. | HealthEvent; views.health_calendar |
| 18 | Health quiz and risk checker | Diabetes risk and stress-level quizzes with simple scoring and advice. | awareness/quizzes.py; views.quiz_take |
| 19 | Myth vs fact | Card section that debunks common health myths, filterable by category. | Myth model; views.myths |
| 20 | Nearby health camps and vaccination info | Admin posts camps; patients filter by area or venue. | HealthCamp model; views.camps |
| 21 | Text-to-speech for articles | Listen button reads the article aloud using the browser Web Speech API. | article_detail.html |
| 22 | Bookmark and share articles | Save favourites and share through a WhatsApp link. | Bookmark model; views.toggle_bookmark |
| 23 | Medicine and water reminders | Daily reminders by notification and email (scheduled command) plus an in-browser water reminder. | MedicineReminder; core/management/commands/send_reminders.py |
| 24 | Emergency contacts and first-aid guide | Helpline numbers and 8 first-aid guides (burns, choking, bleeding, fainting, heart attack, heat stroke, fracture, snake bite). | templates/core/emergency.html |
| 25 | Dark mode and accessibility | Dark theme toggle and larger/smaller text buttons, remembered in the browser. | base.html; static/js/app.js |
| 26 | Chatbot FAQ assistant | Floating chat widget answering common questions by keyword matching, with links to pages. | core/chatbot.py; base.html |
| 27 | Doctor availability calendar view | Week and month calendar of free, booked and leave slots (FullCalendar); click a free slot to book. | views.slots_json; doctor_detail.html |
| 28 | No-show flag | Doctor marks no-shows; repeat no-show patients are flagged and get an extra 2-hour reminder. | views.mark_no_show; User.no_show_count; send_reminders |
| 29 | Admin report export | Download appointments, doctors and users as Excel or PDF. | core/views.export |
| 30 | Audit log | Records creates, updates, deletes, logins, failed logins, approvals and exports with user and IP. | core/signals.py; AuditLog; /manage/audit/ |
| 31 | Doctor verification workflow | New doctors are pending; admin approves or rejects. Only approved doctors are visible and bookable. | DoctorProfile.status; core/views.doctor_review |

## Project layout
```
healthcare/   settings, root urls
accounts/          user (roles), family members, forms, decorators
appointments/      doctors, slots, booking services, waitlist, queue, records, analytics
awareness/         articles, feed, calendar, myths, camps, quizzes, tools, reminders
core/              notifications, audit log, chatbot, admin dashboard, exports, commands
templates/ static/ locale/ scripts/ docs/
```

## Try these flows
1. Log in as `patient_demo`, open **Doctors**, book a slot, open the appointment to see the QR pass.
2. Book the same slot from a second patient account to see **waitlist**; cancel the first booking to see the hold and notification.
3. Log in as `dr_meera`, open the dashboard, complete a visit (add a follow-up), then mark leave to see patient notifications.
4. Log in as `admin`, approve `dr_pending`, open analytics, audit log and exports.
5. Switch the language in the navbar; toggle dark mode and text size.

## Notes and limits
* The code was written and checked statically (syntax, imports, template tags and URL names) but **has not been run end-to-end**. Run the quick start and tell your guide/teammates to report any error text so it can be fixed quickly.
* Double-booking is also protected by a conditional unique constraint; MySQL ignores conditional constraints, so the row lock in `book_slot` is the protection there.
* SMS/WhatsApp reminders are not connected (email and in-app notifications are). Add Twilio or a WhatsApp API inside `core/utils.notify`.
* Kannada/Hindi translations cover the interface labels; please have a native speaker review them. Article content is English.
* Health content, quizzes, calculators and the symptom checker are educational and are not medical advice. Verify the helpline numbers for your state before publishing.
* Windows scheduling: instead of `--loop` you can create a Task Scheduler job that runs `python manage.py send_reminders` every minute.

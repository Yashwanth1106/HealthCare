"""Builds the Kannada and Hindi translation catalogues WITHOUT needing GNU gettext.

Usage (from the project root):   python scripts/build_translations.py
Add new strings to TRANSLATIONS below (msgid must match the text used in {% trans "..." %}),
re-run the script, then restart the server.
"""
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# msgid: (Kannada, Hindi)   -- please have a native speaker review before publishing.
TRANSLATIONS = {
    "Home": ("ಮುಖಪುಟ", "होम"),
    "Doctors": ("ವೈದ್ಯರು", "डॉक्टर"),
    "Symptom Checker": ("ಲಕ್ಷಣ ಪರಿಶೀಲಕ", "लक्षण जाँच"),
    "Health Awareness": ("ಆರೋಗ್ಯ ಜಾಗೃತಿ", "स्वास्थ्य जागरूकता"),
    "Articles": ("ಲೇಖನಗಳು", "लेख"),
    "My Feed": ("ನನ್ನ ಫೀಡ್", "मेरी फ़ीड"),
    "Awareness Calendar": ("ಜಾಗೃತಿ ಕ್ಯಾಲೆಂಡರ್", "जागरूकता कैलेंडर"),
    "Myth vs Fact": ("ಮಿಥ್ಯೆ ಮತ್ತು ಸತ್ಯ", "मिथक बनाम तथ्य"),
    "Health Camps": ("ಆರೋಗ್ಯ ಶಿಬಿರಗಳು", "स्वास्थ्य शिविर"),
    "Health Quiz": ("ಆರೋಗ್ಯ ರಸಪ್ರಶ್ನೆ", "स्वास्थ्य क्विज़"),
    "Health Tools": ("ಆರೋಗ್ಯ ಸಾಧನಗಳು", "स्वास्थ्य उपकरण"),
    "Emergency & First Aid": ("ತುರ್ತು ಮತ್ತು ಪ್ರಥಮ ಚಿಕಿತ್ಸೆ", "आपातकाल और प्राथमिक उपचार"),
    "My Appointments": ("ನನ್ನ ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್‌ಗಳು", "मेरी अपॉइंटमेंट"),
    "Health Records": ("ಆರೋಗ್ಯ ದಾಖಲೆಗಳು", "स्वास्थ्य रिकॉर्ड"),
    "Reminders": ("ಜ್ಞಾಪನೆಗಳು", "रिमाइंडर"),
    "Notifications": ("ಅಧಿಸೂಚನೆಗಳು", "सूचनाएँ"),
    "Profile": ("ಪ್ರೊಫೈಲ್", "प्रोफ़ाइल"),
    "Family Members": ("ಕುಟುಂಬ ಸದಸ್ಯರು", "परिवार के सदस्य"),
    "Login": ("ಲಾಗಿನ್", "लॉगिन"),
    "Register": ("ನೋಂದಣಿ", "पंजीकरण"),
    "Logout": ("ಲಾಗ್ ಔಟ್", "लॉग आउट"),
    "Dashboard": ("ಡ್ಯಾಶ್‌ಬೋರ್ಡ್", "डैशबोर्ड"),
    "Manage": ("ನಿರ್ವಹಣೆ", "प्रबंधन"),
    "Book Appointment": ("ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್ ಬುಕ್ ಮಾಡಿ", "अपॉइंटमेंट बुक करें"),
    "Search": ("ಹುಡುಕಿ", "खोजें"),
    "Urgent Booking": ("ತುರ್ತು ಬುಕಿಂಗ್", "तत्काल बुकिंग"),
    "Join Waitlist": ("ಕಾಯುವ ಪಟ್ಟಿಗೆ ಸೇರಿ", "प्रतीक्षा सूची में जुड़ें"),
    "Cancel": ("ರದ್ದುಮಾಡಿ", "रद्द करें"),
    "Reschedule": ("ಮರುನಿಗದಿ ಮಾಡಿ", "पुनर्निर्धारित करें"),
    "Today's health tip": ("ಇಂದಿನ ಆರೋಗ್ಯ ಸಲಹೆ", "आज की स्वास्थ्य सलाह"),
    "Language": ("ಭಾಷೆ", "भाषा"),
    "Dark mode": ("ಡಾರ್ಕ್ ಮೋಡ್", "डार्क मोड"),
    "Find a doctor": ("ವೈದ್ಯರನ್ನು ಹುಡುಕಿ", "डॉक्टर खोजें"),
    "Welcome to HealthCare": ("ಹೆಲ್ತ್‌ಕೇರ್‌ಗೆ ಸ್ವಾಗತ", "हेल्थकेयर में आपका स्वागत है"),
    "Your health, simplified": ("ನಿಮ್ಮ ಆರೋಗ್ಯ, ಸರಳವಾಗಿ", "आपका स्वास्थ्य, सरल बनाया गया"),
    "Ask our assistant": ("ನಮ್ಮ ಸಹಾಯಕರನ್ನು ಕೇಳಿ", "हमारे सहायक से पूछें"),
    "Send": ("ಕಳುಹಿಸಿ", "भेजें"),
    "Save": ("ಉಳಿಸಿ", "सहेजें"),
    "Read more": ("ಇನ್ನಷ್ಟು ಓದಿ", "और पढ़ें"),
    "Upcoming": ("ಮುಂಬರುವ", "आगामी"),
    "Past": ("ಹಿಂದಿನ", "पिछली"),
}


def write_mo(messages, path):
    """Minimal .mo writer (same algorithm as CPython's Tools/i18n/msgfmt.py)."""
    messages = dict(messages)
    messages[""] = "Content-Type: text/plain; charset=UTF-8\nContent-Transfer-Encoding: 8bit\n"
    keys = sorted(messages)
    ids, strs, offsets = b"", b"", []
    for k in keys:
        kb, vb = k.encode("utf-8"), messages[k].encode("utf-8")
        offsets.append((len(ids), len(kb), len(strs), len(vb)))
        ids += kb + b"\0"
        strs += vb + b"\0"
    keystart = 7 * 4 + 16 * len(keys)
    valuestart = keystart + len(ids)
    koffsets, voffsets = [], []
    for o1, l1, o2, l2 in offsets:
        koffsets += [l1, o1 + keystart]
        voffsets += [l2, o2 + valuestart]
    out = struct.pack("Iiiiiii", 0x950412DE, 0, len(keys), 7 * 4, 7 * 4 + len(keys) * 8, 0, 0)
    out += struct.pack(f"{len(koffsets + voffsets)}i", *(koffsets + voffsets))
    out += ids + strs
    Path(path).write_bytes(out)


def write_po(messages, path, lang):
    lines = ['msgid ""', 'msgstr ""', f'"Language: {lang}\\n"', '"Content-Type: text/plain; charset=UTF-8\\n"', ""]
    for k, v in messages.items():
        lines += [f'msgid "{k}"', f'msgstr "{v}"', ""]
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def main():
    for idx, lang in enumerate(("kn", "hi")):
        folder = ROOT / "locale" / lang / "LC_MESSAGES"
        folder.mkdir(parents=True, exist_ok=True)
        msgs = {k: v[idx] for k, v in TRANSLATIONS.items()}
        write_po(msgs, folder / "django.po", lang)
        write_mo(msgs, folder / "django.mo")
        print(f"{lang}: {len(msgs)} strings written to {folder}")


if __name__ == "__main__":
    main()

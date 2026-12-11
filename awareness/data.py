"""Static awareness data: daily tips and seasonal alerts."""
from datetime import date

HEALTH_TIPS = [
    "Drink water regularly through the day, even before you feel thirsty.",
    "Aim for at least 30 minutes of moderate activity on most days of the week.",
    "Wash your hands with soap for 20 seconds before meals and after using the toilet.",
    "Fill half your plate with vegetables and fruits at lunch and dinner.",
    "Adults generally need 7 to 9 hours of sleep. Keep a regular sleep schedule.",
    "Cut down on added sugar and salt; read the labels on packaged food.",
    "Take a short walking break for every hour you spend sitting.",
    "Do not skip routine check-ups: blood pressure and blood sugar checks catch problems early.",
    "Take deep, slow breaths for two minutes when you feel stressed.",
    "Avoid tobacco in any form, and limit alcohol.",
    "Keep your vaccinations up to date, for yourself and your children.",
    "Cover your mouth and nose when coughing or sneezing, and stay home when sick.",
    "Limit screen time before bed and rest your eyes every 20 minutes (look 20 feet away for 20 seconds).",
    "Include whole grains, pulses and nuts in your meals for fibre and protein.",
    "Talk to someone you trust if you feel low for more than two weeks; mental health matters.",
]

SEASONAL_ALERTS = {
    1: ("Winter care", "Cold and dry air: keep warm, stay hydrated, and watch for breathing problems in children and seniors."),
    2: ("Winter care", "Cold and dry air: keep warm, stay hydrated, and watch for breathing problems in children and seniors."),
    3: ("Summer heat", "Temperatures are rising. Drink plenty of fluids, avoid peak afternoon sun and know the signs of heat stroke."),
    4: ("Summer heat", "Drink plenty of fluids, wear light clothing, and avoid going out in the afternoon heat."),
    5: ("Summer heat", "Heat stroke risk is high. Drink water often, rest in shade, and never leave children in parked vehicles."),
    6: ("Monsoon health", "Monsoon begins: prevent mosquito breeding, drink boiled or filtered water and avoid street food."),
    7: ("Dengue and malaria alert", "Do not let water stagnate around your home. Use mosquito nets and repellents; see a doctor for fever lasting over two days."),
    8: ("Dengue and malaria alert", "Empty coolers, pots and tyres weekly. Seek care early for high fever, body pain or rash."),
    9: ("Dengue and monsoon care", "Mosquito-borne illness remains common. Keep surroundings dry and wear full-sleeved clothes in the evening."),
    10: ("Post-monsoon care", "Cases of dengue and viral fever can continue. Maintain hygiene and drink safe water."),
    11: ("Air quality and cold season", "Air quality may worsen and colds increase. Wash hands often and consider a mask on smoggy days."),
    12: ("Winter care", "Keep warm, eat seasonal fruits and vegetables, and get your flu vaccine if advised by your doctor."),
}


def daily_tip(today=None):
    today = today or date.today()
    return HEALTH_TIPS[today.timetuple().tm_yday % len(HEALTH_TIPS)]


def seasonal_alert(today=None):
    today = today or date.today()
    title, message = SEASONAL_ALERTS[today.month]
    return {"title": title, "message": message}

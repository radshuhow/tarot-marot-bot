from datetime import UTC, date, datetime, time
from math import degrees
from zoneinfo import ZoneInfo

import ephem


def sky(day, zone="UTC"):
    tz = ZoneInfo(zone)
    noon = datetime.combine(day, time(12), tzinfo=tz)
    instant = ephem.Date(noon.astimezone(UTC).replace(tzinfo=None))
    moon = ephem.Moon(instant)
    full = ephem.next_full_moon(instant).datetime().replace(tzinfo=UTC)
    result = {
        "Освещённость Луны": f"{moon.phase:.1f}%",
        "Полнолуние": full.astimezone(tz).strftime("%d.%m.%Y %H:%M"),
    }
    for name, body in [
        ("Солнце", ephem.Sun),
        ("Луна", ephem.Moon),
        ("Венера", ephem.Venus),
        ("Марс", ephem.Mars),
    ]:
        result[name] = (
            f"{degrees(ephem.Ecliptic(body(instant), epoch=instant).lon) % 360:.1f}°"
        )
    return result


def digit(value):
    n = sum(int(s) for s in str(value) if s.isdigit())
    return digit(n) if n > 9 else n


def sign(birth):
    month = birth.month
    return "Козерог Водолей Рыбы Овен Телец Близнецы Рак Лев Дева Весы Скорпион Стрелец".split()[
        (
            month
            - 1
            + int(
                birth.day >= [20, 19, 21, 20, 21, 21, 23, 23, 23, 23, 22, 22][month - 1]
            )
        )
        % 12
    ]


def calculate(profile, today, spread, partner):
    result = sky(today, profile.get("zone", "UTC")) if spread == "Гороскоп" else {}
    if profile.get("birth"):
        birth = date.fromisoformat(profile["birth"])
        result["Знак"] = sign(birth)
        if spread in ("Нумерология", "Совместимость"):
            result["Жизненный путь"] = digit(birth)
        if spread == "Нумерология":
            result["Число дня"] = digit(
                digit(birth.month) + digit(birth.day) + digit(today)
            )
            letters = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"
            name = profile.get("name", "").lower()
            total = sum(
                1 + alphabet.index(c) % 9
                for c in name
                for alphabet in (letters, "abcdefghijklmnopqrstuvwxyz")
                if c in alphabet
            )
            if total:
                result["Число имени"] = digit(total)
    if spread == "Совместимость" and partner:
        result["Знак партнёра"] = sign(partner)
        result["Путь партнёра"] = digit(partner)
    return result

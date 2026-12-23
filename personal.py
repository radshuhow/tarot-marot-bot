"""Shared, resumable profile interview for Telegram and the Mini App."""

import secrets
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sky import digit, sign

LANGUAGES = {
    "ru": "Русский",
    "en": "English",
    "de": "Deutsch",
    "es": "Español",
    "fr": "Français",
    "it": "Italiano",
    "pt": "Português",
}
FOCUS = {
    "love": "Любовь и отношения",
    "ex": "Бывшие и любовные треугольники",
    "money": "Деньги и финансы",
    "work": "Работа и карьера",
    "self": "Самопознание и предназначение",
    "future": "Будущее и жизненные события",
}
GENDERS = ("Женский", "Мужской", "Другой")
RELATIONSHIPS = (
    "Без отношений",
    "В отношениях",
    "В браке",
    "После расставания",
    "Всё сложно",
)
ZONES = {
    "Europe/Moscow": "Москва",
    "Europe/Kyiv": "Киев",
    "Europe/Minsk": "Минск",
    "Asia/Tbilisi": "Тбилиси",
    "Asia/Almaty": "Алматы",
    "Europe/Berlin": "Берлин",
    "Asia/Yekaterinburg": "Екатеринбург",
    "UTC": "Гринвич",
}
ZODIAC = "Овен Телец Близнецы Рак Лев Дева Весы Скорпион Стрелец Козерог Водолей Рыбы".split()
STEPS = {
    "intro": (
        "Давайте знакомиться",
        "Подберём вопросы под вашу ситуацию. Начав анкету, вы разрешаете сохранять ответы и черновик в профиле. Любой вопрос можно пропустить.",
    ),
    "name": (
        "Как к вам обращаться?",
        "Можно выбрать имя из Telegram или написать псевдоним.",
    ),
    "gender": (
        "Какой у вас пол?",
        "Для формы обращения. Можно не указывать — это не влияет на выбор карт.",
    ),
    "birth": (
        "Когда вы родились?",
        "Дата нужна для возраста, знака зодиака и числа жизненного пути. Например, 24.07.1996.",
    ),
    "status": (
        "Вы сейчас в отношениях?",
        "Это поможет подобрать уместные вопросы о любви.",
    ),
    "focus": (
        "Что сейчас важнее всего?",
        "Выберите тему. В ней мы предложим первый вопрос, а остальные темы останутся доступны.",
    ),
    "zone": (
        "Какой у вас часовой пояс?",
        "День и лимиты обновляются по местному времени. Выберите город или введите часовой пояс, например Asia/Tokyo. После первой практики пояс фиксируется.",
    ),
    "reminder": (
        "Напомнить о карте дня?",
        "Одно сообщение в Telegram в выбранный час. Отключить можно в профиле или кнопкой под напоминанием.",
    ),
    "review": (
        "Всё верно?",
        "Проверьте ответы. Их можно изменить в профиле и после сохранения.",
    ),
}


def portrait(profile, today):
    if not profile.get("birth"):
        return None
    birth = date.fromisoformat(profile["birth"])
    zodiac = sign(birth)
    return {
        "age": today.year
        - birth.year
        - ((today.month, today.day) < (birth.month, birth.day)),
        "sign": zodiac,
        "element": ("Огонь", "Земля", "Воздух", "Вода")[ZODIAC.index(zodiac) % 4],
        "path": digit(birth),
    }


def public_profile(profile):
    return {key: value for key, value in profile.items() if not key.startswith("_")}


def new_step(stage, draft):
    return {"stage": stage, "token": secrets.token_hex(6), "draft": draft}


def begin(user, telegram_user=None, *, edit=False):
    profile = user.profile
    state = profile.get("_setup", {})
    if state.get("stage") == "language":
        user.profile = {**profile, "_setup": new_step("zone", state["draft"])}
        return
    if profile.get("_setup", {}).get("token"):
        return
    if not edit and (user.source is not None or set(profile) - {"zone"}):
        return
    if telegram_user:
        language = (telegram_user.language_code or "ru").split("-")[0].lower()
        profile = {
            "name": telegram_user.first_name[:64],
            "language": language if language in LANGUAGES else "ru",
            **profile,
        }
    user.profile = {**profile, "_setup": new_step("intro", {})}


def choices(stage, values):
    if stage == "name" and values.get("name"):
        return {values["name"]: values["name"]}
    if stage == "birth" and values.get("birth"):
        return {
            values["birth"]: date.fromisoformat(values["birth"]).strftime("%d.%m.%Y")
        }
    if stage == "gender":
        return {s: s for s in GENDERS}
    if stage == "status":
        return {s: s for s in RELATIONSHIPS}
    if stage == "focus":
        return FOCUS
    if stage == "zone":
        current = values.get("zone")
        if current and current not in ZONES:
            return {**ZONES, current: current}
        return ZONES
    if stage == "reminder":
        return {
            "off": "Без напоминаний",
            **{str(h): f"{h:02}:00" for h in (8, 9, 13, 20)},
        }
    return {}


def summary(values):
    data = {
        "Имя": values.get("name"),
        "Пол": values.get("gender"),
        "Дата рождения": date.fromisoformat(values["birth"]).strftime("%d.%m.%Y")
        if values.get("birth")
        else None,
        "Отношения": values.get("status"),
        "Тема": FOCUS.get(values.get("focus")),
        "Часовой пояс": ZONES.get(values.get("zone"), values.get("zone"))
        or "По устройству при первом входе",
        "Напоминания": f"{values.get('reminder_hour', 9):02}:00"
        if values.get("notifications")
        else "Выключены",
    }
    return {k: v for k, v in data.items() if v}


def prompt(profile):
    state = profile.get("_setup", {})
    if not state.get("token"):
        return None
    stage = "zone" if state["stage"] == "language" else state["stage"]
    values = {**profile, **state["draft"]}
    title, hint = STEPS[stage]
    current = values.get(stage)
    if stage == "reminder":
        current = (
            str(values.get("reminder_hour", 9))
            if values.get("notifications")
            else "off"
        )
        hint += (
            f" Время: {ZONES.get(values['zone'], values['zone'])}."
            if values.get("zone")
            else " Пояс определится при открытии приложения."
        )
    return {
        "stage": stage,
        "token": state["token"],
        "title": title,
        "hint": hint,
        "index": list(STEPS).index(stage),
        "total": len(STEPS) - 2,
        "current": current or "",
        "options": [
            {"value": k, "label": v} for k, v in choices(stage, values).items()
        ],
        "summary": summary(values) if stage == "review" else {},
    }


def parse_answer(stage, raw, values):
    value = raw.strip()
    options = choices(stage, values)
    for code, label in options.items():
        if value.casefold() in (code.casefold(), label.casefold()):
            value = code
            break
    if stage == "name":
        if (
            not 1 <= len(value) <= 64
            or not value.isprintable()
            or value.startswith("/")
        ):
            raise ValueError("Введите имя одной строкой, до 64 символов.")
    elif stage == "birth":
        for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                birth = datetime.strptime(value, fmt).date()
                break
            except ValueError:
                continue
        else:
            raise ValueError("Такой даты нет. Пример: 24.07.1996.")
        if (
            not date(1900, 1, 1)
            <= birth
            <= datetime.now(ZoneInfo(values.get("zone", "UTC"))).date()
        ):
            raise ValueError(
                "Проверьте год рождения и убедитесь, что дата не в будущем."
            )
        value = birth.isoformat()
    elif stage == "zone":
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError(
                "Выберите город или укажите часовой пояс в формате Europe/Moscow."
            )
    elif stage == "reminder":
        if value == "off":
            return {"notifications": False}
        hour = value.removesuffix(":00")
        if not hour.isascii() or not hour.isdigit() or not 0 <= int(hour) <= 23:
            raise ValueError("Укажите целый час, например 18:00, или выберите кнопку.")
        return {"notifications": True, "reminder_hour": int(hour)}
    elif value not in options:
        raise ValueError("Выберите один из предложенных вариантов.")
    return {stage: value}


class StaleStep(ValueError):
    pass


def advance(user, token, action, value="", *, zone_locked=False):
    """Call under the same user row lock for both transports."""
    profile = user.profile
    state = profile.get("_setup", {})
    if not token or state.get("token") != token:
        raise StaleStep("Этот шаг уже пройден. Продолжите с актуального вопроса.")
    stage = state["stage"]
    draft = dict(state["draft"])
    if stage == "language":
        user.profile = {**profile, "_setup": new_step("zone", draft)}
        return
    steps = list(STEPS)
    if zone_locked:
        draft.pop("zone", None)
    index = steps.index(stage)
    if action == "exit":
        user.profile = {**profile, "_setup": {"stage": "skipped"}}
        return
    if action == "save" and stage == "review":
        if draft.get("birth"):
            parse_answer("birth", draft["birth"], {**profile, **draft})
        user.profile = {**profile, **draft, "_setup": {"stage": "done"}}
        return
    if action == "back" and index:
        index -= 1
    elif stage == "intro" and action == "start":
        index += 1
    elif stage not in ("intro", "review") and action in ("answer", "skip"):
        if action == "answer":
            if stage == "zone" and zone_locked:
                raise ValueError("Часовой пояс уже задан. Пропустите этот шаг.")
            draft.update(parse_answer(stage, value, {**profile, **draft}))
        else:
            for key in (
                ("notifications", "reminder_hour") if stage == "reminder" else (stage,)
            ):
                draft.pop(key, None)
        index += 1
    else:
        raise ValueError("Используйте кнопки под сообщением.")
    if zone_locked and steps[index] == "zone":
        index += -1 if action == "back" else 1
    user.profile = {**profile, "_setup": new_step(steps[index], draft)}

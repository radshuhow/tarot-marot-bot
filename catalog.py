import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

QUESTION_ALIASES = {
    "Что он/она чувствует ко мне?": "Что человек чувствует ко мне?",
    "Какие у него/неё мысли обо мне?": "Какие мысли обо мне?",
    "Думает ли бывший обо мне?": "Думает ли бывший партнер обо мне?",
    "Есть ли у него новая женщина/мужчина?": "Есть ли у него новая женщина?",
}

major = "Шут|Маг|Верховная Жрица|Императрица|Император|Иерофант|Влюблённые|Колесница|Сила|Отшельник|Колесо Фортуны|Справедливость|Повешенный|Смерть|Умеренность|Дьявол|Башня|Звезда|Луна|Солнце|Суд|Мир".split(
    "|"
)
themes = "новое начало|инициатива|интуиция|забота|границы|традиции|выбор|движение|выдержка|уединение|перемены|честность|новый взгляд|завершение|баланс|зависимость|освобождение|надежда|неясность|радость|переоценка|целостность".split(
    "|"
)
deck = dict(zip(major, themes))
for suit, area in zip(
    "Жезлов Кубков Мечей Пентаклей".split(), "действия эмоции мысли ресурсы".split()
):
    for rank, theme in zip(
        "Туз Двойка Тройка Четвёрка Пятёрка Шестёрка Семёрка Восьмёрка Девятка Десятка Паж Рыцарь Королева Король".split(),
        "импульс выбор сотрудничество пауза конфликт обмен оценка практика зрелость итог любопытство решимость понимание мастерство".split(),
    ):
        deck[f"{rank} {suit}"] = f"{area} · {theme}"

PLAN_DAYS = {"BASIC": 30, "PREMIUM": 30, "VIP": 30, "UNLIMITED": 30}
BASE_PLANS = {"FREE", "DAY", "BASIC"}

catalog = dict(
    deck=deck,
    questions=json.loads((ROOT / "questions.json").read_text(encoding="utf-8")),
    plans={
        "FREE": dict(limit=3, gpt_limit=0, rub=0),
        "BASIC": dict(limit=1, gpt_limit=0, rub=199),
        "PREMIUM": dict(limit=3, gpt_limit=0, rub=499),
        "VIP": dict(limit=5, gpt_limit=0, rub=999),
        # Unlimited applies to local readings, never to provider calls.
        "UNLIMITED": dict(limit=0, gpt_limit=10, rub=4990),
    },
    spreads={
        "Три карты": ["Прошлое", "Настоящее", "Будущее"],
        "Карта дня": ["Тема дня"],
        "Гороскоп": [],
        "Нумерология": [],
    },
)


DAILY = {"Карта дня", "Гороскоп"}
BASIC = DAILY | {"Три карты"}
CARD_IDS = {name: i for i, name in enumerate(deck)}

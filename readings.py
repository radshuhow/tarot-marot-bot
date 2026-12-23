"""Deterministic readings; only unmatched requests may go to the AI gateway."""

import json

from catalog import ROOT

BOOK = json.loads((ROOT / "meanings.json").read_text(encoding="utf-8"))
QUESTIONS = BOOK["questions"]

NUMBERS = [
    "",
    "Инициатива. Сделайте первый шаг в деле, которое обычно откладываете.",
    "Сотрудничество. Спросите, как видит ситуацию другой человек, прежде чем решать за двоих.",
    "Самовыражение. Попробуйте объяснить замысел вслух или сделать набросок.",
    "Порядок. Разбейте большую задачу на несколько коротких и назначьте срок первой.",
    "Перемены. Проверьте непривычный вариант на небольшом безопасном примере.",
    "Забота. Вспомните о своих потребностях, прежде чем брать на себя чужие обязательства.",
    "Наблюдение. Выделите время без уведомлений, чтобы отличить факты от догадок.",
    "Ресурсы. Сравните результат с тем, сколько сил и времени вы на него тратите.",
    "Завершение. Выберите одно незавершённое дело и решите, стоит ли его продолжать.",
]
MOON = [
    "Овен",
    "Телец",
    "Близнецы",
    "Рак",
    "Лев",
    "Дева",
    "Весы",
    "Скорпион",
    "Стрелец",
    "Козерог",
    "Водолей",
    "Рыбы",
]
ELEMENTS = [
    "Энергия огня связана с инициативой. Назовите то, чего хотите, и оставьте собеседнику время на ответ.",
    "Стихия земли напоминает о конкретике. Вместо общих обещаний обсудите одно дело и удобное время для него.",
    "Воздух связан с обменом идеями. Задайте открытый вопрос и проверьте, одинаково ли вы понимаете ответ.",
    "Вода обращает внимание на эмоции. Поделитесь впечатлениями, не приписывая другим свои догадки.",
]


def finish(result, source, sections):
    result["source"] = source
    result["sections"] = [{"title": title, "text": text} for title, text in sections]
    result["answer"] = "\n\n".join(f"{title}\n{text}" for title, text in sections)


def from_book(result):
    cards = result["cards"]
    if result["spread"] == "Карта дня":
        card = cards[0]
        meaning, advice = BOOK["daily"][card["name"]]
        finish(
            result, "book", [("Значение карты дня", meaning), ("Совет на день", advice)]
        )
        return True
    entry = QUESTIONS.get(result["question"])
    if not entry or not cards:
        return False
    sections = []
    names = {card["name"] for card in cards}
    for card in cards:
        keywords, meaning = entry["cards"][card["name"]]
        card["theme"] = keywords
        title = (
            f"{card['position']} · {card['name']}"
            if len(cards) > 1
            else "Ответ на вопрос"
        )
        sections.append((title, meaning))
    for pair, (keywords, meaning) in entry["pairs"].items():
        if set(pair.split(" + ")) <= names:
            sections.append((pair, f"{keywords}\n\n{meaning}" if keywords else meaning))
    finish(result, "book", sections)
    return True


def offline(result):
    spread, facts = result["spread"], result["facts"]
    if spread == "Гороскоп":
        index = int(float(facts["Луна"].rstrip("°")) / 30) % 12
        sections = [(f"Луна в знаке {MOON[index]}", ELEMENTS[index % 4])]
        if "Знак" in facts:
            sign = facts["Знак"]
            element = MOON.index(sign) % 4
            sections.append(
                (
                    sign,
                    [
                        "Направьте внимание на один проект. Что можно начать прямо сегодня?",
                        "Опирайтесь на привычный ритм. Что поможет сохранить силы к вечеру?",
                        "Полезно обсудить идею с тем, кто смотрит на неё иначе.",
                        "Запланируйте паузу между встречами, чтобы разобраться в своих ощущениях.",
                    ][element],
                )
            )
    elif spread == "Нумерология":
        sections = [
            (f"{key} · {n}", NUMBERS[n])
            for key, n in facts.items()
            if isinstance(n, int)
        ]
    elif spread == "Совместимость":
        a, b = facts["Жизненный путь"], facts["Путь партнёра"]
        sections = [
            (f"Ваше число · {a}", NUMBERS[a]),
            (f"Число партнёра · {b}", NUMBERS[b]),
            (
                "Общий ритм",
                "У вас совпадает ведущая тема. Обсудите, как делить инициативу, чтобы у каждого оставалось своё пространство."
                if a == b
                else "Обменяйтесь примерами того, как каждый из вас проявляет заботу. Что из этих двух подходов вы хотите попробовать вместе?",
            ),
        ]
    else:
        sections = []
        for card in result["cards"]:
            meaning, advice = BOOK["daily"][card["name"]]
            title = f"{card['position']} · {card['name']}"
            sections.append((title, f"{meaning}\n\n{advice}"))
    finish(result, "local", sections)

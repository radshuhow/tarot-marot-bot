"""Workbook and local readings. These functions never call a provider."""

import json

from catalog import ROOT
from guidance import GUIDES

BOOK = json.loads((ROOT / "meanings.json").read_text(encoding="utf-8"))
QUESTIONS = BOOK["questions"]


def text_of(sections):
    return "\n\n".join(f"{s['title']}\n{s['text']}" for s in sections)


def finish(result, source, sections):
    result["source"] = source
    result["sections"] = [{"title": title, "text": text} for title, text in sections]
    result["answer"] = text_of(result["sections"])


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
    if describe := GUIDES.get(result["spread"]):
        result.update(describe(result["facts"]))
        result["answer"] = text_of(result["sections"])
        result["source"] = "local"
        return
    sections = []
    for card in result["cards"]:
        meaning, advice = BOOK["daily"][card["name"]]
        title = f"{card['position']} · {card['name']}"
        sections.append((title, f"{meaning}\n\n{advice}"))
    finish(result, "local", sections)

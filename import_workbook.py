"""Compile the editorial workbook. No Excel installation or runtime XLSX required."""

import argparse
import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from catalog import ROOT, catalog, deck

TARGET = ROOT / "meanings.json"


def normalize(value):
    value = re.sub(r"^(?:\d+|[IVX]+)\.\s*", "", value.strip())
    return " ".join(value.lower().replace("ё", "е").split())


NAMES = {normalize(name): name for name in deck}
NAMES["жрица"] = "Верховная Жрица"


def rows(book):
    strings = [
        "".join(node.itertext())
        for node in ET.fromstring(book.read("xl/sharedStrings.xml"))
    ]
    sheets = ET.fromstring(book.read("xl/workbook.xml")).find("{*}sheets")
    for index, sheet in enumerate(sheets, 1):
        name = sheet.get("name").strip()
        data = ET.fromstring(book.read(f"xl/worksheets/sheet{index}.xml"))
        for row in data.find("{*}sheetData"):
            cells = {}
            for cell in row:
                value = cell.findtext("{*}v")
                if cell.get("t") == "inlineStr":
                    value = "".join(cell.itertext())
                if value is not None:
                    text = strings[int(value)] if cell.get("t") == "s" else value
                    cells[cell.get("r")[0]] = text.strip()
            if any(cells.values()):
                yield name, int(row.get("r")), [cells.get(col, "") for col in "ABC"]


def compile_book(path):
    daily, questions = {}, {}
    current = None
    groups = list(catalog["questions"].values())
    with ZipFile(path) as book:
        for sheet, number, (a, b, c) in rows(book):
            location = f"{sheet}:{number}"
            if number == 1:
                current = None
            if a == "Сочетание карт" or (a == "Название карты" and c == "Значение"):
                continue
            if a in ("Карта", "Название карты"):
                if sheet == "Карта дня":
                    continue
                # The second regret header actually introduces 78 return answers.
                if (
                    sheet.startswith("2.")
                    and number == 238
                    and c == "Жалеет ли он о расставании?"
                ):
                    c = "Хочет ли он вернуться?"
                if c not in groups[int(sheet.split(".")[0]) - 1] or c in questions:
                    raise ValueError(f"{location}: unexpected question: {c}")
                current = questions[c] = {"cards": {}, "pairs": {}}
                continue
            try:
                names = [NAMES[normalize(part)] for part in a.split("+")]
            except KeyError as exc:
                raise ValueError(f"{location}: unknown card: {a}") from exc
            if len(names) == 2 and current:
                target = current["pairs"]
                if not c:
                    b, c = "", b
            elif len(names) == 1 and b:
                target = daily if sheet == "Карта дня" else current["cards"]
            else:
                raise ValueError(f"{location}: malformed row")
            key = " + ".join(names)
            if not c or key in target:
                raise ValueError(f"{location}: missing text or duplicate: {key}")
            target[key] = [b, c]
    if daily.keys() != deck.keys() or len(questions) != 39:
        raise ValueError("Expected 78 daily cards and 39 questions")
    for question, entries in questions.items():
        if entries["cards"].keys() != deck.keys():
            raise ValueError(f"Incomplete deck: {question}")
    return {"daily": daily, "questions": questions}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xlsx", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = compile_book(args.xlsx)
    if args.check:
        if data != json.loads(TARGET.read_text(encoding="utf-8")):
            raise SystemExit("meanings.json does not match the workbook")
    else:
        TARGET.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    entries = data["questions"].values()
    print(
        f"{len(data['daily'])} daily, {len(entries)} questions, "
        f"{sum(len(e['cards']) for e in entries)} meanings, "
        f"{sum(len(e['pairs']) for e in entries)} pairs"
    )


if __name__ == "__main__":
    main()

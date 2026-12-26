"""Одна и та же выборка ДЗ 1 для обучения, экспорта и проверки сервиса."""
import csv
from pathlib import Path

from service.artifacts import sha
from service.features import FEATURES

SOURCE = Path("input/winequality-red.csv")
SPLIT = Path("input/split_manifest.csv")
FOLDS = range(1, 6)


def unique_rows():
    seen = set()
    with SOURCE.open(encoding="utf-8-sig", newline="") as file:
        for raw in csv.DictReader(file):
            row = {name: float(raw[name]) for name in FEATURES}
            row["quality"] = int(raw["quality"])
            key = tuple(row.values())
            if key not in seen:
                seen.add(key)
                yield row


def load_rows(card):
    if sha(SOURCE) != card["source"]["sha256"]:
        raise ValueError("Файл не соответствует разбиению ДЗ 1")
    rows = []
    with SPLIT.open(encoding="utf-8-sig", newline="") as file:
        for i, (row, split) in enumerate(zip(unique_rows(), csv.DictReader(file), strict=True)):
            if (int(split["clean_row"]) != i or int(split["quality"]) != row["quality"]
                    or not 0 <= row["quality"] <= 10):
                raise ValueError("Неверные индексы или целевые значения")
            rows.append({**row, "fold": int(split["fold"]), "partition": split["partition"]})
    return rows

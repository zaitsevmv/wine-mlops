"""Одинаковое преобразование признаков при обучении и в сервисе."""
import math
from bisect import bisect_right

FEATURES = [
    "fixed acidity", "volatile acidity", "citric acid", "residual sugar",
    "chlorides", "free sulfur dioxide", "total sulfur dioxide",
    "density", "pH", "sulphates", "alcohol",
]


def validate(row):
    if not isinstance(row, dict) or set(row) != set(FEATURES):
        raise ValueError(f"Укажите ровно {len(FEATURES)} показателей из /example")
    for name, x in row.items():
        if type(x) not in (float, int) or not math.isfinite(float(x)) or x < 0:
            raise ValueError(f"Проверьте {name}")
    if not 0 < row["pH"] <= 14 or not 0 < row["alcohol"] <= 100:
        raise ValueError("Проверьте pH и алкоголь")
    if min(row["density"], row["fixed acidity"]) <= 0:
        raise ValueError("Плотность и кислотность должны быть положительными")
    if row["free sulfur dioxide"] > row["total sulfur dioxide"]:
        raise ValueError("Свободный SO₂ превышает общий")
    return row


def transform(row, stats):
    numbers = []
    for name in FEATURES:
        value = row[name]
        if value is None or math.isnan(value):
            value = stats["median"][name]
        numbers.append(max(stats["lower"][name], min(value, stats["upper"][name])))
    # OneHotEncoder из ДЗ 1 сортирует категории как high, low, medium.
    alcohol = numbers[-1]
    return numbers + [int(alcohol > 12), int(alcohol <= 10), int(10 < alcohol <= 12)]


def histogram(values, cuts):
    counts = [0] * (len(cuts) + 1)
    for value in values:
        counts[bisect_right(cuts, value)] += 1
    return counts

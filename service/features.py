"""Одинаковое преобразование признаков при обучении и в сервисе."""
import math
from bisect import bisect_right

FEATURES = [
    "fixed acidity", "volatile acidity", "citric acid", "residual sugar",
    "chlorides", "free sulfur dioxide", "total sulfur dioxide",
    "density", "pH", "sulphates", "alcohol",
]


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

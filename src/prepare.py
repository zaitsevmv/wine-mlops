"""Восстанавливаем разбиение ДЗ 1, сохраняя индексы и пять фолдов."""
from pathlib import Path
from random import Random

import pandas as pd

from service.features import FEATURES
from service.api import validate
from src.common import read, sha


def append_feedback(data, extra):
    """Размеченные образцы добавляем только в обучение, сохраняя старый тест."""
    if extra.empty:
        return data
    if set(extra) != set(FEATURES + ["quality"]):
        raise ValueError("Проверьте столбцы feedback.csv")
    extra = extra.apply(pd.to_numeric, errors="raise")
    if not (extra.quality.between(0, 10) & (extra.quality % 1 == 0)).all():
        raise ValueError("Неверная экспертная оценка")
    for row in extra[FEATURES].to_dict("records"):
        validate(row)
    extra = extra.drop_duplicates()
    if extra.duplicated(FEATURES).any():
        raise ValueError("Согласуйте оценки одинаковых образцов перед обучением")
    known = set(data[FEATURES].itertuples(index=False, name=None))
    new = [tuple(row) not in known for row in extra[FEATURES].itertuples(index=False, name=None)]
    extra = extra.loc[new].copy()
    print("Новых уникальных образцов", len(extra))
    if extra.empty:
        return data
    folds = [i % 5 + 1 for i in range(len(extra))]
    Random(42).shuffle(folds)
    extra["fold"] = folds
    extra["partition"] = "train"
    return pd.concat([data, extra], ignore_index=True)


def prepare():
    source = Path("input/winequality-red.csv")
    card = read("reference/model_card.json")
    if sha(source) != card["source"]["sha256"]:
        raise ValueError("Файл не соответствует разбиению ДЗ 1")
    data = pd.read_csv(source).apply(pd.to_numeric, errors="raise")
    data = data.drop_duplicates().reset_index(drop=True)
    split = pd.read_csv("input/split_manifest.csv").set_index("clean_row")
    if not split.quality.equals(data.quality) or not data.quality.between(0, 10).all():
        raise ValueError("Неверные индексы или целевые значения")
    data["fold"] = split.fold
    data["partition"] = split.partition
    data = append_feedback(data, pd.read_csv("feedback.csv"))
    if data.groupby(FEATURES)[["partition", "fold"]].nunique().gt(1).any().any():
        raise ValueError("Один химический профиль попал в разные выборки")
    out = Path("prepared")
    out.mkdir(exist_ok=True)
    for group in ["train", "test"]:
        rows = data[data.partition == group].drop(columns="partition")
        expected_folds = set(range(1, 6)) if group == "train" else {0}
        expected = card["n_" + group] + (len(data) - len(split) if group == "train" else 0)
        if len(rows) != expected or set(rows.fold) != expected_folds:
            raise ValueError(f"Неверное разбиение {group}")
        rows.to_csv(out / f"{group}.csv", index_label="clean_row", lineterminator="\n")
        print(group, len(rows))


if __name__ == "__main__":
    prepare()

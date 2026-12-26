"""Восстанавливаем разбиение ДЗ 1, сохраняя индексы и пять фолдов."""
from pathlib import Path
from random import Random

import pandas as pd

from service.artifacts import read
from service.features import FEATURES, validate
from src.dataset import FOLDS, load_rows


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
    folds = [FOLDS[i % len(FOLDS)] for i in range(len(extra))]
    Random(42).shuffle(folds)
    extra["fold"] = folds
    extra["partition"] = "train"
    return pd.concat([data, extra], ignore_index=True)


def prepare():
    card = read("reference/model_card.json")
    original = pd.DataFrame(load_rows(card))
    data = append_feedback(original, pd.read_csv("feedback.csv"))
    if data.groupby(FEATURES)[["partition", "fold"]].nunique().gt(1).any().any():
        raise ValueError("Один химический профиль попал в разные выборки")
    out = Path("prepared")
    out.mkdir(exist_ok=True)
    for group in ["train", "test"]:
        rows = data[data.partition == group].drop(columns="partition")
        expected_folds = set(FOLDS) if group == "train" else {0}
        expected = card["n_" + group] + (len(data) - len(original) if group == "train" else 0)
        if len(rows) != expected or set(rows.fold) != expected_folds:
            raise ValueError(f"Неверное разбиение {group}")
        rows.to_csv(out / f"{group}.csv", index_label="clean_row", lineterminator="\n")
        print(group, len(rows))


if __name__ == "__main__":
    prepare()

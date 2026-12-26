"""Сравнение параметров на пяти одинаковых фолдах, без доступа к тесту."""
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from catboost import CatBoostRegressor

from service.artifacts import write
from src.common import export, fit_stats, matrix, scores
from src.dataset import FOLDS


def cross_validate(data, params, variants):
    errors = [[] for _ in variants]
    for fold in FOLDS:
        train, valid = data[data.fold != fold], data[data.fold == fold]
        # Для всех настроек фолд один и тот же. Статистики считаем только на обучении.
        stats = fit_stats(train)
        x_train, x_valid = matrix(train, stats), matrix(valid, stats)
        for variant, values in zip(variants, errors):
            model = CatBoostRegressor(**params, **variant).fit(x_train, train.quality)
            values.append(scores(valid.quality, model.predict(x_valid))["rmse"])

    trials = []
    for variant, values in zip(variants, errors):
        settings = {**variant, "iterations": params["iterations"], "seed": params["random_seed"]}
        trials.append({"params": settings, "fold_rmse": values,
                       "cv_rmse": float(np.mean(values)), "cv_std": float(np.std(values))})
    return trials


def train():
    config = yaml.safe_load(Path("params.yaml").read_text(encoding="utf-8"))
    data = pd.read_csv("prepared/train.csv")
    params = dict(random_seed=config["seed"], iterations=config["iterations"],
                  loss_function="RMSE", thread_count=4, verbose=False, allow_writing_files=False)
    trials = cross_validate(data, params, config["trials"])
    for trial in trials:
        print(trial["params"], round(trial["cv_rmse"], 5))
    winner = min(range(len(trials)), key=lambda i: trials[i]["cv_rmse"])
    stats = fit_stats(data)
    fitted = CatBoostRegressor(**params, **config["trials"][winner])
    fitted.fit(matrix(data, stats), data.quality)
    export(fitted, stats, data, "candidate")
    # Время и идентификатор запуска хранит MLflow. Они меняют хеш даже у одинаковых деревьев.
    metadata = fitted.get_metadata()
    for key in ("model_guid", "train_finish_time"):
        if key in metadata:
            del metadata[key]
    fitted.save_model("candidate/model.cbm")
    write("reports/trials.json", {"winner": winner, "trials": trials})


if __name__ == "__main__":
    train()

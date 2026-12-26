"""Сравнение параметров на пяти одинаковых фолдах, без доступа к тесту."""
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from catboost import CatBoostRegressor

from src.common import export, fit_stats, matrix, scores, write


def train():
    config = yaml.safe_load(Path("params.yaml").read_text(encoding="utf-8"))
    data = pd.read_csv("prepared/train.csv")
    params = dict(random_seed=config["seed"], iterations=config["iterations"],
                  loss_function="RMSE", thread_count=4, verbose=False, allow_writing_files=False)
    trials = []
    for variant in config["trials"]:
        errors = []
        for fold in range(1, 6):
            a, b = data[data.fold != fold], data[data.fold == fold]
            stats = fit_stats(a)
            model = CatBoostRegressor(**params, **variant)
            model.fit(matrix(a, stats), a.quality)
            errors.append(scores(b.quality, model.predict(matrix(b, stats)))["rmse"])
        trial = {"params": {**variant, "iterations": params["iterations"], "seed": config["seed"]},
                 "fold_rmse": errors, "cv_rmse": float(np.mean(errors)),
                 "cv_std": float(np.std(errors))}
        trials.append(trial)
        print(variant, round(trial["cv_rmse"], 5))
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

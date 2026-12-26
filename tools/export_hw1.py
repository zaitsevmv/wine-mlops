"""Однократный перенос доверенной модели ДЗ 1. Готовый экспорт входит в Git."""
import sys
from pathlib import Path

import cloudpickle
import numpy as np
import pandas as pd

from service.artifacts import read, sha, write
from service.features import FEATURES
from service.model import Predictor
from src.common import export, fit_stats, matrix, test_metrics, verify_export
from src.dataset import load_rows


def main(folder):
    card = read("reference/model_card.json")
    path = folder / "models/wine_model.pkl"
    if sha(path) != card["model_sha256"]:
        raise ValueError("Хеш расходится с карточкой ДЗ 1")
    original = cloudpickle.loads(path.read_bytes())
    data = pd.DataFrame(load_rows(card))
    train, test = (data[data.partition == k] for k in ("train", "test"))
    pipe = original.estimator_
    stats = fit_stats(train)
    np.testing.assert_allclose(pipe[:-1].transform(data[FEATURES]), matrix(data, stats))
    pred = original.predict(test[FEATURES])
    saved = pd.read_csv(folder / "results/test_predictions.csv")
    np.testing.assert_array_equal(test.index, saved.clean_row)
    np.testing.assert_allclose(pred, saved.CatBoost, atol=1e-12, rtol=0)
    export(pipe[-1], stats, train, "release")
    _, delta = verify_export(Predictor("release"), test, pred)
    write("reference/predictions.json", dict(zip(map(str, test.index), pred.tolist())))
    metrics = test_metrics(test, pred, len(train), card["selected_cv_rmse"], card["baseline_test_rmse"])
    write("release/metrics.json", metrics)
    write("examples/wine.json", test[FEATURES].iloc[0].to_dict())
    print(metrics, "max delta =", delta)


if __name__ == "__main__":
    main(Path(sys.argv[1]))

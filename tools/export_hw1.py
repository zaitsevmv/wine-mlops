"""Однократный перенос доверенной модели ДЗ 1. Готовый экспорт входит в Git."""
import sys
from pathlib import Path

import cloudpickle
import numpy as np
import pandas as pd

from service.features import FEATURES
from src.common import export, fit_stats, matrix, read, scores, sha, write


def main(folder):
    card = read("reference/model_card.json")
    path = folder / "models/wine_model.pkl"
    if sha(path) != card["model_sha256"]:
        raise ValueError("Хеш расходится с карточкой ДЗ 1")
    original = cloudpickle.loads(path.read_bytes())
    data = pd.read_csv("input/winequality-red.csv").drop_duplicates().reset_index(drop=True)
    split = pd.read_csv("input/split_manifest.csv")
    train, test = (data[split.partition == k] for k in ("train", "test"))
    pipe = original.estimator_
    stats = fit_stats(train)
    np.testing.assert_allclose(pipe[:-1].transform(data[FEATURES]), matrix(data, stats))
    pred = original.predict(test[FEATURES])
    saved = pd.read_csv(folder / "results/test_predictions.csv")
    np.testing.assert_array_equal(test.index, saved.clean_row)
    np.testing.assert_allclose(pred, saved.CatBoost, atol=1e-12, rtol=0)
    export(pipe[-1], stats, train, "release")
    from service.model import Predictor
    predictor = Predictor("release")
    portable = [predictor.predict(row) for row in test[FEATURES].to_dict("records")]
    np.testing.assert_allclose(portable, pred, atol=1e-10, rtol=0)
    write("reference/predictions.json", dict(zip(map(str, test.index), pred.tolist())))
    write("release/metrics.json", {**scores(test.quality, pred), "n_test": len(test),
                                   "n_train": len(train), "cv_rmse": card["selected_cv_rmse"],
                                   "baseline_rmse": card["baseline_test_rmse"]})
    write("examples/wine.json", test[FEATURES].iloc[0].to_dict())
    print(read("release/metrics.json"), "max delta =", max(abs(portable - pred)))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

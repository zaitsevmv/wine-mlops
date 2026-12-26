"""Проверка зафиксированного релиза и нового кандидата на исходном тесте."""
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor

from service.artifacts import read, write
from service.model import Predictor
from src.common import matrix, scores, test_metrics, verify_export


def evaluate_model(model, train, test, reference, cv_rmse):
    baseline = scores(test.quality, np.full(len(test), train.quality.mean()))
    predictions, delta = verify_export(model, test, reference)
    metrics = test_metrics(test, predictions, len(train), cv_rmse, baseline["rmse"])
    result = {**metrics, "max_export_error": delta,
              "rmse_gain_pct": 100 * (1 - metrics["rmse"] / baseline["rmse"])}
    return baseline, metrics, result


def evaluate():
    train = pd.read_csv("prepared/train.csv")
    test = pd.read_csv("prepared/test.csv", index_col="clean_row")
    expected = read("reference/predictions.json")
    card = read("reference/model_card.json")
    release = Predictor("release")
    baseline, metrics, release_result = evaluate_model(
        release, train.iloc[:card["n_train"]], test,
        [expected[str(i)] for i in test.index], card["selected_cv_rmse"])
    for key, value in read("release/metrics.json").items():
        if abs(metrics[key] - value) > 1e-10:
            raise ValueError(f"Расхождение метрики ДЗ 1 {key}")
    print("release", release.version, release_result)

    trials = read("reports/trials.json")
    candidate = Predictor("candidate")
    native = CatBoostRegressor()
    native.load_model("candidate/model.cbm")
    new_baseline, new_metrics, candidate_result = evaluate_model(
        candidate, train, test, native.predict(matrix(test, candidate.stats)),
        trials["trials"][trials["winner"]]["cv_rmse"])
    print("candidate", candidate.version, candidate_result)
    write("reports/candidate_metrics.json", new_metrics)
    write("reports/metrics.json", {"baseline": baseline, "candidate_baseline": new_baseline,
                                   "release": release_result, "candidate": candidate_result})


if __name__ == "__main__":
    evaluate()

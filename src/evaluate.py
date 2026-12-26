"""Проверка зафиксированного релиза и нового кандидата на исходном тесте."""
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor

from service.features import FEATURES
from service.model import Predictor
from src.common import matrix, read, scores, write


def evaluate():
    train = pd.read_csv("prepared/train.csv")
    test = pd.read_csv("prepared/test.csv", index_col="clean_row")
    expected = read("reference/predictions.json")
    new_baseline = scores(test.quality, np.full(len(test), train.quality.mean()))
    card = read("reference/model_card.json")
    original = train.iloc[:card["n_train"]]
    baseline = scores(test.quality, np.full(len(test), original.quality.mean()))
    report = {"baseline": baseline, "candidate_baseline": new_baseline}
    trials = read("reports/trials.json")
    for folder in ("release", "candidate"):
        model = Predictor(folder)
        pred = np.array([model.predict(r) for r in test[FEATURES].to_dict("records")])
        if folder == "release":
            reference = [expected[str(i)] for i in test.index]
            cv = read("reference/model_card.json")["selected_cv_rmse"]
        else:
            native = CatBoostRegressor()
            native.load_model("candidate/model.cbm")
            reference = native.predict(matrix(test, model.stats))
            cv = trials["trials"][trials["winner"]]["cv_rmse"]
        np.testing.assert_allclose(pred, reference, rtol=0, atol=1e-10)
        base = baseline if folder == "release" else new_baseline
        metrics = {**scores(test.quality, pred), "n_train": len(original if folder == "release" else train),
                   "n_test": len(test), "cv_rmse": cv, "baseline_rmse": base["rmse"]}
        if folder == "release":
            for key, value in read("release/metrics.json").items():
                if abs(metrics[key] - value) > 1e-10:
                    raise ValueError(f"Расхождение метрики ДЗ 1 {key}")
        else:
            write("reports/candidate_metrics.json", metrics)
        report[folder] = {**metrics, "max_export_error": float(max(abs(pred - reference))),
                          "rmse_gain_pct": 100 * (1 - metrics["rmse"] / base["rmse"])}
        print(folder, model.version, report[folder])
    write("reports/metrics.json", report)


if __name__ == "__main__":
    evaluate()

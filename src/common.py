import hashlib
from pathlib import Path

import numpy as np
from catboost import CatBoostRegressor

from service.artifacts import checksums, read, write
from service.features import FEATURES, histogram, transform


def fit_stats(frame):
    x = frame[FEATURES].astype(float)
    medians = x.median()
    if medians.isna().any():
        raise ValueError("Есть полностью пустой признак")
    filled = x.fillna(medians)
    return {"median": medians.to_dict(), "lower": filled.quantile(.01).to_dict(),
            "upper": filled.quantile(.99).to_dict()}


def matrix(frame, stats):
    return np.array([transform(row, stats) for row in frame[FEATURES].to_dict("records")])


def scores(y, pred):
    err = np.asarray(y) - np.asarray(pred)
    return {"rmse": float(np.sqrt(np.mean(err**2))), "mae": float(np.abs(err).mean()),
            "r2": float(1 - np.sum(err**2) / np.sum((y - np.mean(y))**2)),
            "within_one": float(np.mean(np.abs(err) <= 1))}


def verify_export(model, test, expected):
    predictions = np.array([model.predict(row) for row in test[FEATURES].to_dict("records")])
    np.testing.assert_allclose(predictions, expected, rtol=0, atol=1e-10)
    return predictions, float(np.max(np.abs(predictions - expected)))


def test_metrics(test, predictions, n_train, cv_rmse, baseline_rmse):
    return {**scores(test.quality, predictions), "n_train": n_train, "n_test": len(test),
            "cv_rmse": cv_rmse, "baseline_rmse": baseline_rmse}


def export(model: CatBoostRegressor, stats, train, folder):
    """Экспорт CatBoost без зависимости от pickle и классов блокнота."""
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    model.save_model(str(folder / "trees.json"), format="json")
    raw = read(folder / "trees.json")
    # Время обучения и случайный идентификатор не влияют на прогноз.
    trees = [{"splits": [[s["float_feature_index"], s["border"]] for s in t["splits"]],
              "leaves": t["leaf_values"]} for t in raw["oblivious_trees"]]
    write(folder / "trees.json", {"scale": raw["scale_and_bias"][0],
                                 "bias": raw["scale_and_bias"][1][0], "trees": trees})
    drift = {}
    for name in FEATURES:
        cuts = sorted(set(train[name].quantile([.2, .4, .6, .8]).tolist()))
        drift[name] = {"cuts": cuts, "counts": histogram(train[name].dropna(), cuts)}
    write(folder / "stats.json", stats)
    write(folder / "reference.json", drift)
    hashes = checksums(folder)
    version = hashlib.sha256("".join(hashes.values()).encode()).hexdigest()[:12]
    write(folder / "version.json", {"version": version, "sha256": hashes})

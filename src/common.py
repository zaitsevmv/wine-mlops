import hashlib
import json
from pathlib import Path

import numpy as np
from catboost import CatBoostRegressor

from service.features import FEATURES, histogram, transform


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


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
    hashes = {f: sha(folder / f) for f in ["trees.json", "stats.json", "reference.json"]}
    version = hashlib.sha256("".join(hashes.values()).encode()).hexdigest()[:12]
    write(folder / "version.json", {"version": version, "sha256": hashes})

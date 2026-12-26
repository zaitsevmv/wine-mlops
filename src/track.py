"""Отдельный этап позволяет заново логировать результаты из кеша DVC."""
import os
from pathlib import Path

os.environ.setdefault("MLFLOW_ENABLE_ARTIFACTS_PROGRESS_BAR", "false")
from mlflow.tracking import MlflowClient

from src.common import read, sha, write

EXPERIMENT = "wine-quality"


def track():
    root = Path(".tracking").resolve()
    root.mkdir(exist_ok=True)
    uri = "sqlite:///" + (root / "mlflow.db").as_posix()
    client = MlflowClient(tracking_uri=uri)
    exp = client.get_experiment_by_name(EXPERIMENT)
    exp_id = exp.experiment_id if exp else client.create_experiment(
        EXPERIMENT, artifact_location=(root / "artifacts").as_uri())
    data = read("reports/trials.json")
    metrics = read("reports/metrics.json")
    dataset = sha("input/winequality-red.csv")
    runs = {}

    def log(name, params, scores, artifacts=(), folds=()):
        run = client.create_run(exp_id, run_name=name, tags={
            "dataset_sha256": dataset, "model": "CatBoostRegressor",
            "config_sha256": sha("params.yaml"), "stage": name.split("-")[0],
            "feedback_sha256": sha("feedback.csv") if not name.startswith("release") else "none"})
        key = run.info.run_id
        try:
            for k, v in params.items():
                client.log_param(key, k, v)
            for i, value in enumerate(folds, 1):
                client.log_metric(key, "fold_rmse", value, step=i)
            for k, v in scores.items():
                client.log_metric(key, k, v)
            for path in artifacts:
                if Path(path).is_dir():
                    client.log_artifacts(key, path, artifact_path=path)
                else:
                    client.log_artifact(key, path)
            client.set_terminated(key)
            runs[name] = key
            print(name, key)
        except Exception:
            client.set_terminated(key, status="FAILED")
            raise

    for i, row in enumerate(data["trials"], 1):
        log(f"cv-{i}", row["params"], {"cv_rmse": row["cv_rmse"], "cv_std": row["cv_std"]},
            folds=row["fold_rmse"])
    winner = data["trials"][data["winner"]]
    log("candidate-" + read("candidate/version.json")["version"], winner["params"],
        metrics["candidate"], ["candidate", "params.yaml", "reports/metrics.json",
                               "reports/trials.json", "reports/candidate_metrics.json"])
    card = read("reference/model_card.json")
    log("release-" + read("release/version.json")["version"],
        {k.split("__")[-1]: v for k, v in card["selected_parameters"].items()},
        metrics["release"], ["release", "reference/model_card.json"])
    write(root / "last_run.json", runs)
    write(root / "receipt.json", {"experiment": EXPERIMENT, "runs": list(runs)})


if __name__ == "__main__":
    track()

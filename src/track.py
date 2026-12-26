"""Отдельный этап позволяет заново логировать результаты из кеша DVC."""
import os
from pathlib import Path

os.environ.setdefault("MLFLOW_ENABLE_ARTIFACTS_PROGRESS_BAR", "false")
from mlflow.tracking import MlflowClient

from service.artifacts import read, sha, write
from src.dataset import SOURCE

EXPERIMENT = "wine-quality"
TRACKING = Path(".tracking").resolve()


def tracking_client():
    TRACKING.mkdir(exist_ok=True)
    return MlflowClient(tracking_uri="sqlite:///" + (TRACKING / "mlflow.db").as_posix())


def track():
    client = tracking_client()
    exp = client.get_experiment_by_name(EXPERIMENT)
    exp_id = exp.experiment_id if exp else client.create_experiment(
        EXPERIMENT, artifact_location=(TRACKING / "artifacts").as_uri())
    data = read("reports/trials.json")
    metrics = read("reports/metrics.json")
    tags = {"dataset_sha256": sha(SOURCE), "model": "CatBoostRegressor",
            "config_sha256": sha("params.yaml")}
    feedback = sha("feedback.csv")
    runs = {}

    def log(name, params, scores, artifacts=(), folds=()):
        stage = name.split("-")[0]
        run = client.create_run(exp_id, run_name=name, tags={
            **tags, "stage": stage, "feedback_sha256": "none" if stage == "release" else feedback})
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
    write(TRACKING / "last_run.json", runs)
    write(TRACKING / "receipt.json", {"experiment": EXPERIMENT, "runs": list(runs)})


if __name__ == "__main__":
    track()

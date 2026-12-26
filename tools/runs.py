"""Сводка последних экспериментов из MLflow, включая проверку артефактов."""
import json
from pathlib import Path

from mlflow.tracking import MlflowClient


def main():
    root = Path(".tracking").resolve()
    ids = json.loads((root / "last_run.json").read_text())
    client = MlflowClient(tracking_uri="sqlite:///" + (root / "mlflow.db").as_posix())
    print("Запуск                   CV RMSE      RMSE       MAE     R²    Статус")
    for name, key in ids.items():
        run = client.get_run(key)
        metrics = run.data.metrics
        cols = [f"{metrics[k]:.4f}" if k in metrics else "—"
                for k in ("cv_rmse", "rmse", "mae", "r2")]
        print(f"{name:24}", *(f"{s:>8}" for s in cols), run.info.status)
        if run.info.status != "FINISHED":
            raise RuntimeError(key)
        if name.startswith("cv-"):
            if len(client.get_metric_history(key, "fold_rmse")) != 5:
                raise ValueError("Потеряны метрики отдельных фолдов")
        else:
            folder = name.split("-")[0]
            paths = {file.path for file in client.list_artifacts(key, folder)}
            if f"{folder}/trees.json" not in paths:
                raise FileNotFoundError(f"Нет модели для {key}")


if __name__ == "__main__":
    main()

"""Сборка отдельной версии для проверки без перезаписи ДЗ 1."""
import shutil
from pathlib import Path

from service.artifacts import MODEL_FILES, read
from service.model import Predictor
from service.monitor import RMSE_LIMIT


def main():
    model = Predictor("candidate")
    metrics = read("reports/candidate_metrics.json")
    if metrics["rmse"] >= min(RMSE_LIMIT, metrics["baseline_rmse"]):
        raise ValueError("Кандидат не прошёл порог по RMSE")
    dest = Path(".local") / "next"
    dest.mkdir(parents=True, exist_ok=True)
    for name in (*MODEL_FILES, "version.json"):
        shutil.copyfile(Path("candidate") / name, dest / name)
    shutil.copyfile("reports/candidate_metrics.json", dest / "metrics.json")
    if Predictor(dest).version != model.version:
        raise ValueError("Ошибка подготовки модели")
    print("Подготовлена версия", model.version, "для отдельной проверки в", dest)


if __name__ == "__main__":
    main()

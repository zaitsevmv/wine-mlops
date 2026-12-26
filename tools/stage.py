"""Сборка отдельной версии для проверки без перезаписи ДЗ 1."""
import json
import shutil
from pathlib import Path

from service.model import Predictor


def main():
    model = Predictor("candidate")
    metrics = json.loads(Path("reports/candidate_metrics.json").read_text())
    if metrics["rmse"] >= min(.75, metrics["baseline_rmse"]):
        raise ValueError("Кандидат не прошёл порог по RMSE")
    dest = Path(".local") / "next"
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("reference.json", "stats.json", "trees.json", "version.json"):
        shutil.copyfile(Path("candidate") / name, dest / name)
    shutil.copyfile("reports/candidate_metrics.json", dest / "metrics.json")
    if Predictor(dest).version != model.version:
        raise ValueError("Ошибка подготовки модели")
    print("Подготовлена версия", model.version, "для отдельной проверки в", dest)


if __name__ == "__main__":
    main()

"""Проверка запущенного сервиса без библиотек обучения и исходной таблицы."""
import argparse
import json
import math
from pathlib import Path

from tools.demo import call


def check(url):
    health = call(url + "/health")
    if health["status"] != "ok":
        raise RuntimeError(health)
    before = call(url + "/metrics")
    result = call(url + "/predict", call(url + "/example"))
    after = call(url + "/metrics")
    version = health["version"]
    if not all(entry["version"] == version for entry in (before, result, after)):
        raise RuntimeError("Во время проверки изменилась версия")
    if after["total"] <= before["total"] or not math.isfinite(result["quality"]):
        raise RuntimeError("Не удалось проверить прогноз или запись в журнал")
    release = json.loads(Path("release/version.json").read_text(encoding="utf-8"))
    if version == release["version"]:
        expected = json.loads(Path("reference/predictions.json").read_text(encoding="utf-8"))["2"]
        if not math.isclose(result["quality"], expected, abs_tol=1e-10, rel_tol=0):
            raise ValueError("Прогноз расходится с ДЗ 1")
    print(f"OK | {version} | прогноз {result['quality']:.4f} | запросов {after['total']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8011")
    args = parser.parse_args()
    check(args.url.rstrip("/"))

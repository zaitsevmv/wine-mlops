"""Проверка запущенного сервиса без библиотек обучения и исходной таблицы."""
import argparse
import math

from service.artifacts import read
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
    release = read("release/version.json")
    if version == release["version"]:
        # При экспорте в /example сохраняется первый тестовый образец.
        predictions = read("reference/predictions.json")
        expected = predictions[min(predictions, key=int)]
        if not math.isclose(result["quality"], expected, abs_tol=1e-10, rel_tol=0):
            raise ValueError("Прогноз расходится с ДЗ 1")
    print(f"OK | {version} | прогноз {result['quality']:.4f} | запросов {after['total']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8011")
    args = parser.parse_args()
    check(args.url.rstrip("/"))

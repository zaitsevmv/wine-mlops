"""Демонстрация по зафиксированному тесту ДЗ 1, без сторонних пакетов."""
import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from service.artifacts import read
from service.features import FEATURES
from src.dataset import load_rows


def call(url, data=None, status=200):
    body = json.dumps(data).encode() if data is not None else None
    req = Request(url, body, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=10) as r:
            result = r.status, json.load(r)
    except HTTPError as e:
        result = e.code, json.load(e)
    if result[0] != status:
        raise RuntimeError(result)
    return result[1]


def samples():
    for i, row in enumerate(load_rows(read("reference/model_card.json"))):
        if row["partition"] == "test":
            yield str(i), {name: row[name] for name in FEATURES}, row["quality"]


def demo(url, shift=False):
    saved = read("reference/predictions.json")
    diff = []
    for i, row, grade in samples():
        if shift:
            row.update({"alcohol": 14, "pH": 3.9})
        p = call(url + "/predict", row)
        if not shift:
            diff.append(abs(p["quality"] - saved[i]))
            call(url + "/feedback", {"id": p["id"], "quality": grade})
    if not shift:
        if len(diff) != len(saved) or max(diff) > 1e-10:
            raise ValueError("Прогнозы расходятся с ДЗ 1")
        print(f"Проверено {len(diff)} прогнозов. Максимальное отклонение {max(diff):.2g}")
        call(url + "/predict", {"alcohol": -1}, status=422)
    m = call(url + "/metrics")
    print(json.dumps({k: v for k, v in m.items() if k not in {"history", "previous_psi"}},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8010")
    parser.add_argument("--shift", action="store_true",
                        help="Искусственно сместить pH и алкоголь без добавления оценок")
    args = parser.parse_args()
    demo(args.url.rstrip("/"), args.shift)

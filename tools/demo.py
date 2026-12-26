"""Демонстрация по зафиксированному тесту ДЗ 1, без сторонних пакетов."""
import argparse
import csv
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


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
    with Path("input/split_manifest.csv").open(encoding="utf-8-sig") as f:
        split = list(csv.DictReader(f))
    with Path("input/winequality-red.csv").open(encoding="utf-8-sig") as f:
        seen = set()
        for row in csv.DictReader(f):
            key = tuple(float(x) for x in row.values())
            if key in seen:
                continue
            seen.add(key)
            i = len(seen) - 1
            if split[i]["partition"] == "test":
                grade = int(row.pop("quality"))
                yield str(i), {k: float(v) for k, v in row.items()}, grade


def demo(url, shift=False):
    records = list(samples())
    saved = json.loads(Path("reference/predictions.json").read_text(encoding="utf-8"))
    diff = []
    for i, row, grade in records:
        if shift:
            row.update({"alcohol": 14, "pH": 3.9})
        p = call(url + "/predict", row)
        if not shift:
            diff.append(abs(p["quality"] - saved[i]))
            call(url + "/feedback", {"id": p["id"], "quality": grade})
    if not shift:
        if len(diff) != 218 or max(diff) > 1e-10:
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

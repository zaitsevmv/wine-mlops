"""Учебный HTTP-сервис для локального запуска, только стандартная библиотека."""
import json
import math
import os
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from service.features import FEATURES
from service.model import Predictor
from service.monitor import Journal

ROOT = Path(__file__).resolve().parents[1]


def validate(row):
    if not isinstance(row, dict) or set(row) != set(FEATURES):
        raise ValueError("Укажите ровно 11 показателей из /example")
    for name, x in row.items():
        if type(x) not in (float, int) or not math.isfinite(float(x)) or x < 0:
            raise ValueError(f"Проверьте {name}")
    if not 0 < row["pH"] <= 14 or not 0 < row["alcohol"] <= 100:
        raise ValueError("Проверьте pH и алкоголь")
    if min(row["density"], row["fixed acidity"]) <= 0:
        raise ValueError("Плотность и кислотность должны быть положительными")
    if row["free sulfur dioxide"] > row["total sulfur dioxide"]:
        raise ValueError("Свободный SO₂ превышает общий")
    return row


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Прогнозы и ошибки отдельно записываем в SQLite.

    def send(self, status, data, mime="application/json"):
        payload = data if isinstance(data, bytes) else json.dumps(
            data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ["/", "/dashboard"]:
            return self.send(200, (ROOT / "service/dashboard.html").read_bytes(), "text/html")
        if path == "/health":
            return self.send(200, {"status": "ok", "version": self.server.model.version})
        if path == "/metrics":
            return self.send(200, self.server.log.metrics())
        if path == "/example":
            return self.send(200, (ROOT / "examples/wine.json").read_bytes())
        if path == "/model":
            return self.send(200, (self.server.folder / "metrics.json").read_bytes())
        self.send(404, {"error": "Маршрут не найден"})

    def body(self):
        size = int(self.headers.get("Content-Length", "0"))
        if self.headers.get_content_type() != "application/json" or not 0 < size <= 16384:
            raise ValueError("Нужен JSON размером до 16 КБ")
        return json.loads(self.rfile.read(size))

    def do_POST(self):
        path = urlsplit(self.path).path
        if path == "/feedback":
            try:
                data = self.body()
                if (not isinstance(data, dict) or set(data) != {"id", "quality"}
                        or not isinstance(data["id"], str)):
                    raise ValueError("Нужны id и quality")
                status = self.server.log.feedback(data["id"], data["quality"])
                result = {200: "Оценка сохранена", 409: "Оценка уже есть", 404: "Прогноз не найден"}
                return self.send(status, {"message": result[status]})
            except (ValueError, OverflowError, RecursionError) as e:
                return self.send(422, {"error": str(e)})
        if path != "/predict":
            return self.send(404, {"error": "Маршрут не найден"})

        start = time.perf_counter()
        key = uuid.uuid4().hex
        row = pred = error = None
        try:
            row = validate(self.body())
        except (ValueError, OverflowError, RecursionError) as e:
            status, error = 422, str(e)
        else:
            try:
                pred = self.server.model.predict(row)
                status = 200
            except Exception:
                traceback.print_exc()
                status, error = 500, "Ошибка модели"
        elapsed = (time.perf_counter() - start) * 1000
        self.server.log.log(key, status, elapsed, row, pred, error)
        self.send(status, {"id": key, "version": self.server.model.version,
                           **({"error": error} if error else {"quality": pred})})


def make_server(host, port, db, folder=ROOT / "release"):
    model = Predictor(folder)
    log = Journal(db, model)
    server = ThreadingHTTPServer((host, port), Handler)
    server.model, server.log, server.folder = model, log, Path(folder)
    return server


if __name__ == "__main__":
    with make_server(os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8010")),
                     os.getenv("DB_PATH", ".local/events.sqlite"),
                     os.getenv("MODEL_DIR", ROOT / "release")) as http:
        print(f"Wine Quality | {http.model.version} | http://{http.server_address[0]}:"
              f"{http.server_port}/", flush=True)
        http.serve_forever()

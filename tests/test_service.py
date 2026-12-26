import math
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.request import urlopen

from service.api import make_server
from service.artifacts import read
from service.features import validate
from service.model import Predictor
from service.monitor import Journal, summary
from service.prometheus import render
from tools.demo import call, samples


class WineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "events.sqlite"
        self.model = Predictor("release")
        self.log = Journal(self.db, self.model)
        self.sample = read("examples/wine.json")

    def test_damaged_model(self):
        folder = shutil.copytree("release", self.db.parent / "copy")
        (folder / "stats.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "stats.json"):
            Predictor(folder)

    def test_original_predictions_and_metrics(self):
        saved = read("reference/predictions.json")
        errors = []
        for index, row, y in samples():
            pred = self.model.predict(validate(row))
            self.assertAlmostEqual(pred, saved[index], places=10)
            errors.append(pred - y)
        self.assertEqual(len(errors), 218)
        self.assertAlmostEqual(math.sqrt(sum(x*x for x in errors)/218), .6660177899061878)
        self.assertAlmostEqual(sum(map(abs, errors))/218, .5131573101989432)

    def test_api_and_persistence(self):
        with make_server("127.0.0.1", 0, self.db) as http:
            worker = threading.Thread(target=http.serve_forever, daemon=True)
            worker.start()
            url = f"http://127.0.0.1:{http.server_port}"
            try:
                self.assertEqual(call(url + "/health")["version"], self.model.version)
                self.assertIsNone(call(url + "/metrics")["error_rate"])
                result = call(url + "/predict", call(url + "/example"))
                self.assertAlmostEqual(result["quality"], 5.303470926456313)
                call(url + "/predict", {}, 422)
                data = {"id": result["id"], "quality": 5}
                call(url + "/feedback", {**data, "id": "not-found"}, 404)
                call(url + "/feedback", {**data, "quality": 15}, 422)
                call(url + "/feedback", data)
                call(url + "/feedback", data, 409)
                self.assertEqual(call(url + "/metrics")["error_rate"], .5)
                with urlopen(url + "/prometheus", timeout=5) as response:
                    self.assertIn("text/plain; version=0.0.4", response.headers["Content-Type"])
                    self.assertEqual(response.read(), render(call(url + "/metrics")))
            finally:
                http.shutdown()
                worker.join()
        after = Journal(self.db, self.model).metrics()
        self.assertEqual(after["n_feedback"], 1)
        self.assertAlmostEqual(after["rmse"], abs(result["quality"] - 5))

    def test_drift_requires_two_windows(self):
        for i in range(199):
            self.log.log(str(i), 200, 1, self.sample, 5)
        self.assertFalse(self.log.metrics()["retrain"])
        self.log.log("200", 200, 1, self.sample, 5)
        self.assertTrue(self.log.metrics()["retrain"])
        self.assertIn("alcohol", self.log.metrics()["sustained"])
        text = render(self.log.metrics()).decode()
        for window in ("current", "previous"):
            self.assertEqual(text.count(f'window="{window}"'), 11)
        self.assertIn(f'wine_retrain{{version="{self.model.version}"}} 1\n', text)

    def test_prometheus_empty_and_partial_windows(self):
        empty = render(self.log.metrics()).decode()
        self.assertNotIn("wine_rmse{", empty)
        self.assertNotIn("wine_p95_ms{", empty)
        self.assertNotIn("wine_psi{", empty)
        self.log.log("a", 200, 1, self.sample, 6.5)
        self.log.feedback("a", 6)
        self.log.log("b", 422, 2, error="invalid")
        text = render(self.log.metrics()).decode()
        samples = dict(line.rsplit(" ", 1) for line in text.splitlines() if not line.startswith("#"))
        for name, value in (("predictions_total", 2), ("error_rate", .5), ("rmse", .5),
                            ("p95_ms", 2), ("retrain", 0)):
            self.assertEqual(float(samples[f'wine_{name}{{version="{self.model.version}"}}']), value)
        self.assertNotIn("wine_psi{", text)
        self.assertNotIn("invalid", text)

    def test_rmse_requires_100_labels(self):
        for i in range(100):
            self.log.log(str(i), 200, 1, self.sample, 5)
            if i == 99:
                self.assertFalse(self.log.metrics()["retrain"])
            self.log.feedback(str(i), 7)
        self.assertTrue(self.log.metrics()["retrain"])
        self.assertEqual(self.log.metrics()["rmse"], 2)

    def test_limits(self):
        for invalid in [{"alcohol": -1}, {"density": 0}, {"pH": 15}, {"pH": False},
                        {"free sulfur dioxide": 999}, {"pH": float("nan")}, {"quality": 6}]:
            with self.assertRaises(ValueError):
                validate({**self.sample, **invalid})
        rows = [{"latency_ms": i, "status": 422 if i > 98 else 200} for i in range(1, 101)]
        self.assertEqual(summary(rows)["p95_ms"], 95)
        self.assertEqual(summary(rows)["error_rate"], .02)


if __name__ == "__main__":
    unittest.main()

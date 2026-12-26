import math
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

from service.api import make_server
from service.artifacts import read
from service.features import validate
from service.model import Predictor
from service.monitor import Journal, summary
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

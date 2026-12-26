import csv
import importlib.util
import tempfile
import unittest
from pathlib import Path

from service.artifacts import read
from service.model import Predictor
from service.monitor import Journal
from tools.feedback import export


class FeedbackTests(unittest.TestCase):
    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            db, output = Path(tmp) / "log.sqlite", Path(tmp) / "review.csv"
            journal = Journal(db, Predictor("release"))
            row = read("examples/wine.json")
            journal.log("a", 200, .5, row, 5.3)
            journal.log("b", 200, .7, row, 5.3)
            journal.feedback("b", 6)
            export(db, output)
            with output.open(encoding="utf-8") as f:
                records = list(csv.DictReader(f))
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["quality"], "6")

    @unittest.skipUnless(importlib.util.find_spec("pandas"), "Нужно окружение обучения")
    def test_holdout_exclusion(self):
        import pandas as pd
        from src.prepare import append_feedback
        demo = {**read("examples/wine.json"), "quality": 5}
        train_test = pd.DataFrame([{**demo, "partition": "test", "fold": 0}])
        extra = pd.DataFrame([{**demo, "quality": 6}, {**demo, "alcohol": 11.4}])
        combined = append_feedback(train_test, extra)
        self.assertEqual(list(combined.partition), ["test", "train"])
        self.assertEqual(list(combined.quality), [5, 5])
        self.assertGreater(combined.fold.iloc[1], 0)


if __name__ == "__main__":
    unittest.main()

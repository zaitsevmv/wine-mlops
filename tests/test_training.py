import importlib.util
import unittest
from unittest.mock import patch

from service.artifacts import read
from src.dataset import FOLDS, load_rows


@unittest.skipUnless(importlib.util.find_spec("catboost"), "Нужно окружение обучения")
class TrainingTests(unittest.TestCase):
    def test_one_training_only_preparation_per_fold(self):
        import pandas as pd
        from src.train import cross_validate, fit_stats

        data = pd.DataFrame(load_rows(read("reference/model_card.json")))
        train = data[data.partition == "train"]
        params = dict(iterations=2, random_seed=42, verbose=False, allow_writing_files=False)
        with patch("src.train.fit_stats", wraps=fit_stats) as stats:
            trials = cross_validate(train, params, [{"depth": 2}, {"depth": 3}])

        self.assertEqual(len(trials), 2)
        self.assertEqual(stats.call_count, len(FOLDS))
        for fold, call in zip(FOLDS, stats.call_args_list):
            pd.testing.assert_frame_equal(call.args[0], train[train.fold != fold])
        for trial in trials:
            self.assertEqual(len(trial["fold_rmse"]), len(FOLDS))

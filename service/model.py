"""Исполнение симметричных деревьев CatBoost без сторонних библиотек."""
import hashlib
import json
from array import array
from pathlib import Path

from service.features import transform


class Predictor:
    def __init__(self, folder):
        folder = Path(folder)

        def read(name):
            return json.loads((folder / name).read_text(encoding="utf-8"))

        manifest = read("version.json")
        for name in ["trees.json", "stats.json", "reference.json"]:
            actual = hashlib.sha256((folder / name).read_bytes()).hexdigest()
            if actual != manifest["sha256"][name]:
                raise ValueError(f"Неверная контрольная сумма {name}")
        self.version = manifest["version"]
        self.stats = read("stats.json")
        self.reference = read("reference.json")
        data = read("trees.json")
        self.trees = data["trees"]
        self.bias, self.scale = data["bias"], data["scale"]

    def predict(self, row):
        # CatBoost сравнивает числа в формате float32, в том числе на границах.
        values = array("f", transform(row, self.stats))
        total = 0.0
        for tree in self.trees:
            index = 0
            for level, (feature, border) in enumerate(tree["splits"]):
                if values[feature] > border:
                    index |= 1 << level
            total += tree["leaves"][index]
        return total * self.scale + self.bias

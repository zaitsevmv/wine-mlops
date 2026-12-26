"""Исполнение симметричных деревьев CatBoost без сторонних библиотек."""
from array import array
from pathlib import Path

from service.artifacts import checksums, read
from service.features import transform


class Predictor:
    def __init__(self, folder):
        folder = Path(folder)

        manifest = read(folder / "version.json")
        for name, actual in checksums(folder).items():
            if actual != manifest["sha256"][name]:
                raise ValueError(f"Неверная контрольная сумма {name}")
        self.version = manifest["version"]
        self.stats = read(folder / "stats.json")
        self.reference = read(folder / "reference.json")
        data = read(folder / "trees.json")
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

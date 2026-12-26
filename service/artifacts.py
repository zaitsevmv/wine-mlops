"""Чтение и запись файлов модели без зависимостей от библиотек обучения."""
import hashlib
import json
from pathlib import Path

# Порядок файлов определяет идентификатор версии.
MODEL_FILES = ("trees.json", "stats.json", "reference.json")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def checksums(folder):
    return {name: sha(folder / name) for name in MODEL_FILES}

"""Экспорт оценок экспертов из SQLite для ручной проверки."""
import argparse
import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from service.features import FEATURES


def export(db, output):
    if not db.is_file():
        raise FileNotFoundError(db)
    output.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as con:
        entries = con.execute("""SELECT features, quality FROM requests
            WHERE status=200 AND quality IS NOT NULL ORDER BY feedback_at""").fetchall()
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FEATURES + ["quality"], lineterminator="\n")
        writer.writeheader()
        for row, grade in entries:
            writer.writerow({**json.loads(row), "quality": grade})
    print(f"Оценок в {output} — {len(entries)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(".local/events.sqlite"))
    parser.add_argument("--out", type=Path, default=Path(".local/review.csv"))
    args = parser.parse_args()
    export(args.db, args.out)

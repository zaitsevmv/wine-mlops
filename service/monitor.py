"""Журнал запросов, обратная связь и мониторинг одной версии модели."""
import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from service.features import FEATURES, histogram

WINDOW = 100
PSI_LIMIT = .20
RMSE_LIMIT = .75
MIN_DRIFT = 2


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def psi(expected, actual):
    """PSI со сглаживанием пустых интервалов."""
    def shares(counts):
        total = sum(counts) + .5 * len(counts)
        return [(n + .5) / total for n in counts]
    return sum((a - e) * math.log(a / e) for a, e in zip(shares(actual), shares(expected)))


def drift(rows, reference):
    values = [json.loads(r["features"]) for r in rows]
    return {name: psi(ref["counts"], histogram([x[name] for x in values], ref["cuts"]))
            for name, ref in reference.items()}


def summary(rows):
    latencies = sorted(r["latency_ms"] for r in rows)
    n = len(rows)
    errors = sum(r["status"] >= 400 for r in rows)
    return {"requests": n, "errors": errors, "error_rate": errors / n if n else None,
            "p95_ms": latencies[math.ceil(.95 * n) - 1] if n else None,
            "mean_ms": sum(latencies) / n if n else None}


class Journal:
    def __init__(self, path, model):
        self.path, self.model = Path(path), model
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS requests(
                    id TEXT PRIMARY KEY, created TEXT, version TEXT, status INTEGER,
                    latency_ms REAL, features TEXT, prediction REAL, error TEXT,
                    quality INTEGER, feedback_at TEXT);
                CREATE INDEX IF NOT EXISTS by_version ON requests(version, created);
            """)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def log(self, key, status, elapsed, features=None, prediction=None, error=None):
        with self.db() as db:
            db.execute("""INSERT INTO requests
                (id,created,version,status,latency_ms,features,prediction,error)
                VALUES (?,?,?,?,?,?,?,?)""",
                       (key, now(), self.model.version, status, elapsed,
                        json.dumps(features) if features else None, prediction, error))

    def feedback(self, key, quality):
        if type(quality) is not int or not 0 <= quality <= 10:
            raise ValueError("Нужна целая оценка от 0 до 10")
        with self.db() as db:
            n = db.execute("""UPDATE requests SET quality=?, feedback_at=?
                              WHERE id=? AND status=200 AND quality IS NULL""",
                           (quality, now(), key)).rowcount
            if n:
                return 200
            row = db.execute("SELECT id FROM requests WHERE id=? AND status=200", (key,)).fetchone()
            return 409 if row else 404

    def metrics(self):
        version = self.model.version
        with self.db() as db:
            def recent(condition="", order="rowid DESC", limit=WINDOW):
                return db.execute(f"""SELECT * FROM requests WHERE version=? {condition}
                    ORDER BY {order} LIMIT ?""", (version, limit)).fetchall()
            requests = recent()
            valid = recent("AND status=200", limit=2 * WINDOW)
            labeled = recent("AND quality IS NOT NULL", "feedback_at DESC, rowid DESC")
            total = db.execute("SELECT count(*) FROM requests WHERE version=?", (version,)).fetchone()[0]

        def block(rows):
            return drift(rows, self.model.reference) if len(rows) == WINDOW else {}

        current, previous = block(valid[:WINDOW]), block(valid[WINDOW:])
        changed = [f for f in FEATURES if current.get(f, 0) >= PSI_LIMIT]
        sustained = [f for f in changed if previous.get(f, 0) >= PSI_LIMIT]
        rmse = (math.sqrt(sum((r["quality"] - r["prediction"])**2 for r in labeled)
                          / len(labeled)) if labeled else None)
        reasons = []
        if len(sustained) >= MIN_DRIFT:
            reasons.append("Устойчивый дрейф " + ", ".join(sustained))
        if len(labeled) == WINDOW and rmse > RMSE_LIMIT:
            limit = str(RMSE_LIMIT).replace(".", ",")
            reasons.append(f"RMSE выше {limit} на последних {WINDOW} оценках")
        return {"version": version, "total": total, "window": WINDOW, **summary(requests),
                "history": [{"ms": r["latency_ms"], "status": r["status"]} for r in reversed(requests)],
                "valid": len(valid), "psi": current, "previous_psi": previous,
                "threshold": PSI_LIMIT, "min_drift": MIN_DRIFT,
                "changed": changed, "sustained": sustained,
                "n_feedback": len(labeled), "rmse": rmse, "rmse_limit": RMSE_LIMIT,
                "retrain": bool(reasons), "reasons": reasons}

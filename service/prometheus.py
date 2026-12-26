"""Метрики из того же снимка журнала, что и у /metrics."""
import json


def render(metrics):
    lines = []
    version = json.dumps(metrics["version"])

    def emit(name, value, kind="gauge", labels=""):
        if value is None:
            return  # В пустом окне нет измерения, ноль был бы ложным.
        metric = "wine_" + name
        if not labels:
            lines.append(f"# TYPE {metric} {kind}")
        lines.append(f"{metric}{{version={version}{labels}}} {value}")

    emit("predictions_total", metrics["total"], "counter")
    for name in ("requests", "errors", "error_rate", "p95_ms", "mean_ms", "valid",
                 "n_feedback", "rmse", "rmse_limit", "min_drift", "window"):
        emit(name, metrics[name])
    emit("psi_limit", metrics["threshold"])
    emit("changed_features", len(metrics["changed"]) if metrics["psi"] else None)
    emit("sustained_features", len(metrics["sustained"]) if metrics["previous_psi"] else None)
    emit("retrain", int(metrics["retrain"]))
    lines.append("# TYPE wine_psi gauge")
    for window, values in (("current", metrics["psi"]), ("previous", metrics["previous_psi"])):
        for feature, value in values.items():
            emit("psi", value, labels=f',window="{window}",feature={json.dumps(feature)}')
    return ("\n".join(lines) + "\n").encode()

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def safe_slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("_")[:100] or "unknown"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_chart(raw: dict[str, Any], symbol: str, requested_mode: str) -> dict[str, Any]:
    charts = raw.get("charts") or []
    if not charts:
        raise ValueError("No Highcharts chart found")

    chart = max(
        charts,
        key=lambda c: sum(len(s.get("points", [])) for s in c.get("series", [])),
    )

    title = chart.get("title") or ""
    rows: dict[float, dict[str, Any]] = defaultdict(
        lambda: {"call": 0.0, "put": 0.0, "vol_settle": None}
    )
    ranges: list[dict[str, Any]] = []

    for series in chart.get("series", []):
        name = (series.get("name") or "").strip().lower()

        for point in series.get("points", []):
            category = point.get("category")
            x = point.get("x")
            y = point.get("y")

            strike: Any = category if category not in (None, "") else x
            if isinstance(strike, str):
                try:
                    strike = float(strike.replace(",", "").strip())
                except ValueError:
                    strike = None

            if name == "ranges":
                ranges.append(
                    {
                        "x": x,
                        "y": y,
                        "low": point.get("low"),
                        "high": point.get("high"),
                        "name": point.get("name"),
                    }
                )
                continue

            if not isinstance(strike, (int, float)) or not math.isfinite(float(strike)):
                continue

            strike = float(strike)
            if name == "call":
                rows[strike]["call"] = float(y or 0)
            elif name == "put":
                rows[strike]["put"] = float(y or 0)
            elif "vol settle" in name:
                rows[strike]["vol_settle"] = None if y is None else float(y)

    data = [
        {
            "strike": int(k) if k.is_integer() else k,
            "call": v["call"],
            "put": v["put"],
            "vol_settle": v["vol_settle"],
        }
        for k, v in sorted(rows.items())
    ]

    title_lower = title.lower()
    detected_mode = requested_mode
    if "intraday" in title_lower:
        detected_mode = "Intraday"
    elif "oi change" in title_lower or "open interest change" in title_lower:
        detected_mode = "OI Change"
    elif "open interest" in title_lower or re.search(r"\boi\b", title_lower):
        detected_mode = "OI"

    payload = {
        "schema_version": 1,
        "source": "CME QuikStrike Highcharts",
        "symbol": symbol,
        "requested_mode": requested_mode,
        "mode": detected_mode,
        "chart_title": title,
        "captured_at_utc": utc_now(),
        "source_url": raw.get("url"),
        "totals": {
            "call": sum(r["call"] for r in data),
            "put": sum(r["put"] for r in data),
        },
        "ranges": ranges,
        "data": data,
    }
    payload["metrics"] = calculate_metrics(payload)
    return payload


def calculate_metrics(dataset: dict[str, Any]) -> dict[str, Any]:
    rows = dataset.get("data", [])
    if not rows:
        return {}

    call_wall = max(rows, key=lambda r: r["call"])
    put_wall = max(rows, key=lambda r: r["put"])
    call_total = dataset["totals"]["call"]
    put_total = dataset["totals"]["put"]

    metrics: dict[str, Any] = {
        "call_wall": {"strike": call_wall["strike"], "value": call_wall["call"]},
        "put_wall": {"strike": put_wall["strike"], "value": put_wall["put"]},
        "put_call_ratio": (put_total / call_total) if call_total else None,
    }

    if dataset.get("mode") == "OI":
        strikes = [float(r["strike"]) for r in rows]
        best_strike = None
        best_pain = None

        for settlement in strikes:
            pain = 0.0
            for row in rows:
                strike = float(row["strike"])
                pain += max(settlement - strike, 0) * row["call"]
                pain += max(strike - settlement, 0) * row["put"]

            if best_pain is None or pain < best_pain:
                best_pain = pain
                best_strike = settlement

        metrics["max_pain"] = {
            "strike": (
                int(best_strike)
                if best_strike is not None and best_strike.is_integer()
                else best_strike
            ),
            "total_intrinsic_payout_units": best_pain,
        }

    return metrics


def save_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

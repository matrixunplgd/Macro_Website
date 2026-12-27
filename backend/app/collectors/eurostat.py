"""Eurostat Statistics API adapter.

Eurostat currently serves the latest dataset snapshot, not a version history.
This module therefore parses and validates snapshots but deliberately does not
write them to scoring observations: dataset-level update timestamps are not
observation-level release timestamps and must not be used for point-in-time
backtests. Promotion requires a release-calendar mapping or a versioned source.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

BASE_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data"

# Dataset IDs and filters are explicit so a future change is reviewable.
DATASETS = {
    "hicp_yoy": {
        "code": "prc_hicp_minr",
        "params": {"geo": "EA21", "unit": "RCH_A", "coicop": "CP00", "lang": "en"},
        "indicator": "cpi_yoy",
        "frequency": "monthly",
    },
    "unemployment": {
        "code": "une_rt_m",
        "params": {"geo": "EA21", "age": "Y15-74", "sex": "T", "s_adj": "SA",
                   "unit": "PC_ACT", "lang": "en"},
        "indicator": "unemployment",
        "frequency": "monthly",
    },
    "gdp_qoq": {
        "code": "namq_10_gdp",
        "params": {"geo": "EA21", "na_item": "B1GQ", "unit": "CLV_PCH_PRE",
                   "s_adj": "SCA", "lang": "en"},
        "indicator": "gdp_qoq",
        "frequency": "quarterly",
    },
}


@dataclass(frozen=True)
class EurostatObservation:
    period: date
    value: float
    flag: str | None = None


@dataclass(frozen=True)
class EurostatSnapshot:
    dataset: str
    updated: str | None
    observations: tuple[EurostatObservation, ...]


def _period(value: str) -> date:
    """Convert Eurostat TIME_PERIOD labels to the first day of the period."""
    value = str(value)
    if len(value) == 7 and value[4] == "-" and value[5] == "Q":
        quarter = int(value[6])
        if quarter not in (1, 2, 3, 4):
            raise ValueError(f"Invalid Eurostat quarter: {value}")
        return date(int(value[:4]), 1 + (quarter - 1) * 3, 1)
    if len(value) == 7 and value[4] == "-":
        return date(int(value[:4]), int(value[5:7]), 1)
    if len(value) == 4 and value.isdigit():
        return date(int(value), 1, 1)
    raise ValueError(f"Unsupported Eurostat TIME_PERIOD: {value}")


def parse_jsonstat(payload: dict[str, Any], dataset: str) -> EurostatSnapshot:
    """Flatten a JSON-stat response without inventing release dates."""
    if payload.get("class") != "dataset":
        raise ValueError("Eurostat response is not a JSON-stat dataset")
    ids = payload.get("id")
    sizes = payload.get("size")
    dimensions = payload.get("dimension")
    values = payload.get("value")
    if not isinstance(ids, list) or not isinstance(sizes, list) or not isinstance(dimensions, dict):
        raise ValueError("Malformed Eurostat JSON-stat dimensions")
    if len(ids) != len(sizes) or "time" not in ids:
        raise ValueError("Eurostat dataset must expose aligned dimensions including time")

    indexes: list[list[str]] = []
    for dimension_id, size in zip(ids, sizes):
        dimension = dimensions.get(dimension_id, {})
        category = dimension.get("category", {})
        index = category.get("index", {})
        if isinstance(index, dict):
            ordered = [key for key, _ in sorted(index.items(), key=lambda item: item[1])]
        elif isinstance(index, list):
            ordered = index
        else:
            raise ValueError(f"Missing category index for {dimension_id}")
        if len(ordered) != size:
            raise ValueError(f"Dimension size mismatch for {dimension_id}")
        indexes.append(ordered)

    if isinstance(values, list):
        flat = {str(i): value for i, value in enumerate(values)}
    elif isinstance(values, dict):
        flat = values
    else:
        raise ValueError("Eurostat dataset has no numeric values")

    flags = payload.get("status", {})
    if not isinstance(flags, dict):
        flags = {}
    observations = []
    total = 1
    for size in sizes:
        total *= size
    for flat_index in range(total):
        key = str(flat_index)
        raw = flat.get(key)
        if raw is None:
            continue
        remainder = flat_index
        coordinates = [0] * len(sizes)
        for position in range(len(sizes) - 1, -1, -1):
            coordinates[position] = remainder % sizes[position]
            remainder //= sizes[position]
        time_position = ids.index("time")
        period = _period(indexes[time_position][coordinates[time_position]])
        flag = flags.get(key)
        observations.append(EurostatObservation(period, float(raw), flag))
    observations.sort(key=lambda item: item.period)
    return EurostatSnapshot(dataset=dataset, updated=payload.get("updated"),
                            observations=tuple(observations))


def fetch_snapshot(dataset_key: str, *, client: httpx.Client | None = None) -> EurostatSnapshot:
    """Fetch one filtered latest snapshot. Does not persist or score the values."""
    if dataset_key not in DATASETS:
        raise ValueError(f"Unknown Eurostat dataset: {dataset_key}")
    spec = DATASETS[dataset_key]
    url = f"{BASE_URL}/{spec['code']}"
    if client is not None:
        response = client.get(url, params=spec["params"], timeout=30)
    else:
        response = httpx.get(url, params=spec["params"], timeout=30,
                             follow_redirects=True,
                             headers={"User-Agent": "FXMacroIntelligence/1.0"})
    response.raise_for_status()
    return parse_jsonstat(response.json(), spec["code"])

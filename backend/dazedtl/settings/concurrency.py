"""User-editable Live API concurrency settings stored in settings/concurrency.json."""

from __future__ import annotations

import json
import os
from pathlib import Path

from dazedtl.storage import write_json

FILENAME = "concurrency.json"
MIN_LIVE_WORKERS = 1
DEFAULT_LIVE_WORKERS = 6
MAX_LIVE_WORKERS = 10
DEFAULT_PARALLEL_EVENTS = False
MIN_PARALLEL_EVENTS_MIN_UNITS = 1
DEFAULT_PARALLEL_EVENTS_MIN_UNITS = 1000
MAX_PARALLEL_EVENTS_MIN_UNITS = 1_000_000

LIVE_WORKERS_ENV = "DAZEDTL_LIVE_WORKERS"
PARALLEL_EVENTS_ENV = "DAZEDTL_PARALLEL_EVENTS"
PARALLEL_EVENTS_MIN_UNITS_ENV = "DAZEDTL_PARALLEL_EVENTS_MIN_UNITS"


def defaults() -> dict:
    return {
        "liveWorkers": DEFAULT_LIVE_WORKERS,
        "parallelEvents": DEFAULT_PARALLEL_EVENTS,
        "parallelEventsMinUnits": DEFAULT_PARALLEL_EVENTS_MIN_UNITS,
    }


def _path(workspace: str | Path) -> Path:
    return Path(workspace) / "settings" / FILENAME


def validate(
    *,
    live_workers: object,
    parallel_events: object,
    parallel_events_min_units: object,
) -> dict:
    if (
        type(live_workers) is not int
        or not MIN_LIVE_WORKERS <= live_workers <= MAX_LIVE_WORKERS
    ):
        raise ValueError(
            f"Simultaneous files must be a whole number from {MIN_LIVE_WORKERS} to {MAX_LIVE_WORKERS}."
        )
    if not isinstance(parallel_events, bool):
        raise ValueError("Parallelize large event files must be on or off.")
    if (
        type(parallel_events_min_units) is not int
        or not MIN_PARALLEL_EVENTS_MIN_UNITS
        <= parallel_events_min_units
        <= MAX_PARALLEL_EVENTS_MIN_UNITS
    ):
        raise ValueError(
            f"Minimum lines per file must be a whole number from {MIN_PARALLEL_EVENTS_MIN_UNITS} to {MAX_PARALLEL_EVENTS_MIN_UNITS}."
        )
    return {
        "liveWorkers": live_workers,
        "parallelEvents": parallel_events,
        "parallelEventsMinUnits": parallel_events_min_units,
    }


def load(workspace: str | Path) -> dict:
    """Load saved concurrency settings, falling back cleanly to defaults."""
    target = _path(workspace)
    if not target.is_file():
        return defaults()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return defaults()
        return validate(
            live_workers=raw.get("liveWorkers", DEFAULT_LIVE_WORKERS),
            parallel_events=raw.get("parallelEvents", DEFAULT_PARALLEL_EVENTS),
            parallel_events_min_units=raw.get(
                "parallelEventsMinUnits", DEFAULT_PARALLEL_EVENTS_MIN_UNITS
            ),
        )
    except OSError, ValueError:
        return defaults()


def save(
    workspace: str | Path,
    *,
    live_workers: object,
    parallel_events: object,
    parallel_events_min_units: object,
) -> dict:
    validated = validate(
        live_workers=live_workers,
        parallel_events=parallel_events,
        parallel_events_min_units=parallel_events_min_units,
    )
    target = _path(workspace)
    target.parent.mkdir(parents=True, exist_ok=True)
    write_json(target, validated)
    return describe(workspace)


def describe(workspace: str | Path) -> dict:
    saved = load(workspace)
    overrides = [
        name
        for name in (
            LIVE_WORKERS_ENV,
            PARALLEL_EVENTS_ENV,
            PARALLEL_EVENTS_MIN_UNITS_ENV,
        )
        if os.environ.get(name, "").strip()
    ]
    return {
        "liveWorkers": saved["liveWorkers"],
        "parallelEvents": saved["parallelEvents"],
        "parallelEventsMinUnits": saved["parallelEventsMinUnits"],
        "envOverrides": overrides,
    }


def worker_env(workspace: str | Path) -> dict[str, str]:
    """Environment variables for spawned workers.

    Explicit launch-time environment variables always take precedence over the
    saved GUI settings.
    """
    saved = load(workspace)
    values = {
        LIVE_WORKERS_ENV: str(saved["liveWorkers"]),
        PARALLEL_EVENTS_ENV: "1" if saved["parallelEvents"] else "0",
        PARALLEL_EVENTS_MIN_UNITS_ENV: str(saved["parallelEventsMinUnits"]),
    }
    for name in list(values):
        if os.environ.get(name, "").strip():
            values[name] = os.environ[name]
    return values

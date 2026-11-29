"""Loads config.yaml and fills in defaults."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "device": {
        "serial": None,          # e.g. "127.0.0.1:5555"; None = the only connected device
        "adb_path": "adb",
    },
    "game": {
        "package": "",           # find it with: python -m kingshot_bot find-package king
        "launch_timeout": 90,    # seconds to wait for the city screen after launching
        "home_template": "system/home_anchor",  # something always visible on the city screen
    },
    "vision": {
        "templates_dir": "templates",
        "reference_width": 1080,  # screen width the templates were captured at
        "threshold": 0.85,
    },
    "humanize": {
        "tap_spread": 0.25,
        "pause_min": 0.4,
        "pause_max": 1.2,
    },
    "schedule": {
        "active_hours": [7, 24],          # local hours the bot may run [start, end)
        "session_minutes": [25, 45],      # play for this long...
        "break_minutes": [5, 20],         # ...then take a break this long
        "idle_poll_seconds": 30,
        "retry_failed_minutes": 5,
        "state_file": "state.json",
    },
    "recovery": {
        "kicked_template": "system/logged_in_elsewhere",
        "reconnect_template": "system/reconnect",
        "kicked_wait_minutes": 30,        # someone is playing on the phone: wait this long
        "max_dismiss_attempts": 6,
    },
    "ai_fallback": {
        "enabled": False,
        "model": "claude-opus-5-5",
        "effort": "low",
        "max_calls_per_hour": 10,
    },
    "tasks": {},
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    data = yaml.safe_load(path.read_text()) if path.exists() else {}
    cfg = _merge(DEFAULTS, data or {})
    # Resolve relative paths against the config file's folder.
    base = path.resolve().parent
    for section, key in (("vision", "templates_dir"), ("schedule", "state_file")):
        p = Path(cfg[section][key])
        if not p.is_absolute():
            cfg[section][key] = str(base / p)
    return cfg

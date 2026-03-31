"""Append-only A/B run logs (JSONL)."""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from fin_demo.config import AB_RUNS_DIR

Mode = Literal["control", "treatment"]


def log_run(
    demo: str,
    mode: Mode,
    scenario_id: str,
    duration_sec: float,
    steps: int,
    hit_ground_truth: bool | None,
    extra: dict[str, Any] | None = None,
) -> Path:
    AB_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = AB_RUNS_DIR / "runs.jsonl"
    record = {
        "id": str(uuid.uuid4()),
        "ts": time.time(),
        "demo": demo,
        "mode": mode,
        "scenario_id": scenario_id,
        "duration_sec": round(duration_sec, 4),
        "steps": steps,
        "hit_ground_truth": hit_ground_truth,
        "extra": extra or {},
    }
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path

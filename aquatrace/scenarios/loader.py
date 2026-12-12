"""Declarative JSON scenario loader with filename-match and duplicate-ID validation."""

from __future__ import annotations

import json
from pathlib import Path

from aquatrace.schemas.simulation import SimulationConfig

PRESETS_DIR = Path(__file__).resolve().parent / "presets"


def list_scenarios(presets_dir: Path | None = None) -> list[str]:
    """Return sorted valid scenario IDs and verify zero duplicates or filename mismatches."""
    root = presets_dir or PRESETS_DIR
    if not root.exists():
        return []
    seen_ids: dict[str, Path] = {}
    for p in sorted(root.glob("*.json")):
        raw = json.loads(p.read_text(encoding="utf-8"))
        cfg = SimulationConfig.model_validate(raw)
        if not p.stem.startswith(cfg.scenario_id):
            raise ValueError(
                f"Scenario filename '{p.name}' does not match scenario_id '{cfg.scenario_id}'."
            )
        if cfg.scenario_id in seen_ids:
            raise ValueError(
                f"Duplicate scenario_id '{cfg.scenario_id}' in '{p.name}' and '{seen_ids[cfg.scenario_id].name}'."
            )
        seen_ids[cfg.scenario_id] = p
    return sorted(seen_ids.keys())


def load_scenario(scenario_id: str, presets_dir: Path | None = None) -> SimulationConfig:
    """Load and validate a declarative scenario by ID (returns a fresh deep copy)."""
    root = presets_dir or PRESETS_DIR
    list_scenarios(root)  # Enforces duplicate-ID and filename integrity checks across directory
    matches = sorted(root.glob(f"{scenario_id}*.json"))
    for p in matches:
        cfg = SimulationConfig.model_validate(json.loads(p.read_text(encoding="utf-8")))
        if cfg.scenario_id == scenario_id:
            return cfg
    raise FileNotFoundError(f"Scenario '{scenario_id}' not found in '{root}'.")

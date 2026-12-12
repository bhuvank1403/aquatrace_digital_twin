"""CSV and structured JSON simulation report exporter."""

from __future__ import annotations

import json

import pandas as pd

from aquatrace.schemas.simulation import SimulationConfig


def export_timeseries_csv(df: pd.DataFrame) -> bytes:
    """Serialize observable (or evaluation) simulation table cleanly to UTF-8 CSV bytes."""
    return df.to_csv(index=False).encode("utf-8")


def export_report_json(
    scenario_id: str,
    baseline_mode: str,
    evaluation_metrics: dict[str, object],
    latest_evidence_summary: dict[str, object],
    disclaimer: str = (
        "Synthetic simulation outputs only. Not empirically calibrated field groundwater data. "
        "Positive head residuals indicate possible unexplained hydraulic stress, not legal proof."
    ),
) -> bytes:
    payload = {
        "scenario_id": scenario_id,
        "baseline_mode": baseline_mode,
        "disclaimer": disclaimer,
        "evaluation_metrics": evaluation_metrics,
        "latest_detection_evidence": latest_evidence_summary,
    }
    return json.dumps(payload, indent=2).encode("utf-8")


def serialize_scenario_json(config: SimulationConfig) -> bytes:
    return config.model_dump_json(indent=2).encode("utf-8")

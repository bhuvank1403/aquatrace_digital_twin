"""Layer E post-hoc evaluation and export package."""

from aquatrace.evaluation.exporter import (
    export_report_json,
    export_timeseries_csv,
    serialize_scenario_json,
)
from aquatrace.evaluation.metrics import (
    benchmark_methods_dataframe,
    build_timeseries_dataframe,
    evaluate_detection_run,
)

__all__ = [
    "benchmark_methods_dataframe",
    "build_timeseries_dataframe",
    "evaluate_detection_run",
    "export_report_json",
    "export_timeseries_csv",
    "serialize_scenario_json",
]

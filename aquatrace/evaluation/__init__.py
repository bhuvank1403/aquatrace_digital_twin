"""Layer E post-hoc evaluation and export package."""

from aquatrace.evaluation.exporter import (
    build_operational_event_report,
    export_operational_event_csv,
    export_operational_event_json,
    export_operational_event_markdown,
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
    "build_operational_event_report",
    "build_timeseries_dataframe",
    "evaluate_detection_run",
    "export_operational_event_csv",
    "export_operational_event_json",
    "export_operational_event_markdown",
    "export_report_json",
    "export_timeseries_csv",
    "serialize_scenario_json",
]

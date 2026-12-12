"""Stage 4A.1 — Lazy Single-Active-View Routing & Revision-Keyed Cache Verification Tests."""

from __future__ import annotations

from pathlib import Path
import unittest.mock as mock

from streamlit.testing.v1 import AppTest

import aquatrace.ui.panels as panels
import aquatrace.ui.state as state
from aquatrace.scenarios.loader import load_scenario
from aquatrace.ui.state import DigitalTwinController

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_stage4a1_lazy_routing_spies_inactive_builders_not_called() -> None:
    """Verify items 1-8: only active view executes; inactive 3D, exporters, and sandbox evaluation are NOT called;
    navigation preserves controller identity, does not advance time, and preserves selected view state.
    """
    counts = {"3d": 0, "json": 0, "eval": 0}
    orig_3d = panels.build_aquifer_3d_figure
    orig_json = state.export_operational_event_json
    orig_eval = DigitalTwinController.compute_post_hoc_evaluation

    def spy_3d(*args, **kwargs):
        counts["3d"] += 1
        return orig_3d(*args, **kwargs)

    def spy_json(*args, **kwargs):
        counts["json"] += 1
        return orig_json(*args, **kwargs)

    def spy_eval(self, *args, **kwargs):
        counts["eval"] += 1
        return orig_eval(self, *args, **kwargs)

    with (
        mock.patch.object(panels, "build_aquifer_3d_figure", spy_3d),
        mock.patch.object(state, "export_operational_event_json", spy_json),
        mock.patch.object(DigitalTwinController, "compute_post_hoc_evaluation", spy_eval),
    ):
        at = AppTest.from_file(APP_PATH, default_timeout=60).run()
        assert not at.exception
        at.selectbox(key="sidebar_scenario_select").set_value("S14").run()
        at.button(key="btn_load_scenario").click().run()
        [b for b in at.button if b.label == "Run +10"][0].click().run()
        assert not at.exception

        ctrl = at.session_state["aquatrace_controller"]
        ctrl_id = id(ctrl)
        t_before = ctrl.session.clock.current_time_days

        # Overview active: 0 3D, 0 report exporter, 0 sandbox evaluation calls
        counts = {k: 0 for k in counts}
        at.run()
        assert not at.exception
        assert counts == {"3d": 0, "json": 0, "eval": 0}

        # Digital Twin active: 1 operational 3D call, 0 exporter, 0 sandbox eval
        counts = {k: 0 for k in counts}
        at.radio(key="aquatrace_primary_nav").set_value("Digital Twin").run()
        assert not at.exception
        assert counts == {"3d": 1, "json": 0, "eval": 0}

        # Monitoring & Intelligence -> Evidence Reports active: exporter called once, 0 3D, 0 sandbox eval
        counts = {k: 0 for k in counts}
        at.radio(key="aquatrace_primary_nav").set_value("Monitoring & Intelligence").run()
        at.radio(key="aquatrace_monitoring_nav").set_value("Evidence Reports").run()
        assert not at.exception
        assert counts["3d"] == 0 and counts["eval"] == 0 and counts["json"] == 1

        # Passive rerun on Evidence Reports hits cache (0 new export_operational_event_json calls)
        counts = {k: 0 for k in counts}
        at.run()
        assert counts["json"] == 0

        # Simulation Sandbox active: 1 truth 3D + 1 post-hoc eval
        counts = {k: 0 for k in counts}
        at.radio(key="aquatrace_primary_nav").set_value("Simulation Sandbox").run()
        assert not at.exception
        assert counts["3d"] == 1 and counts["eval"] == 1

        # Controller identity, time, and selected view persisted across navigation
        assert id(at.session_state["aquatrace_controller"]) == ctrl_id
        assert ctrl.session.clock.current_time_days == t_before
        assert at.session_state["aquatrace_primary_nav"] == "Simulation Sandbox"


def test_stage4a1_observable_df_cache_invalidation_isolation_and_passive_reports() -> None:
    """Verify items 9-16: cache reuse, invalidation on step/reset/reload/replace,
    deep-copy mutation safety, cross-session isolation, and passive report generation.
    """
    build_calls = 0
    orig_build = state.build_timeseries_dataframe

    def spy_build(*args, **kwargs):
        nonlocal build_calls
        build_calls += 1
        return orig_build(*args, **kwargs)

    with mock.patch.object(state, "build_timeseries_dataframe", spy_build):
        ctrl_a = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
        ctrl_b = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
        ctrl_a.step_n(5)
        ctrl_b.step_n(5)

        # First call misses; second call hits cache
        df1 = ctrl_a.get_observable_timeseries_df("pz_1")
        assert build_calls == 1
        assert not any(c.startswith("gt_") for c in df1.columns)

        df2 = ctrl_a.get_observable_timeseries_df("pz_1")
        assert build_calls == 1

        # Mutating returned copy must not corrupt cached copy
        df1.iloc[0, 0] = -999.0
        df3 = ctrl_a.get_observable_timeseries_df("pz_1")
        assert df3.iloc[0, 0] != -999.0

        # Separate session has distinct session_uid and misses independently
        assert ctrl_a.session_uid != ctrl_b.session_uid
        _ = ctrl_b.get_observable_timeseries_df("pz_1")
        assert build_calls == 2

        # Step advancement invalidates cache
        ctrl_a.step_once()
        _ = ctrl_a.get_observable_timeseries_df("pz_1")
        assert build_calls == 3

        # Reset invalidates cache
        ctrl_a.reset()
        assert len(ctrl_a._observable_df_cache) == 0
        ctrl_a.step_n(3)
        _ = ctrl_a.get_observable_timeseries_df("pz_1")
        assert build_calls == 4

        # Reloading the same scenario invalidates cache
        ctrl_a.load_new_config(load_scenario("S14"))
        assert len(ctrl_a._observable_df_cache) == 0
        ctrl_a.step_n(2)
        _ = ctrl_a.get_observable_timeseries_df("pz_1")
        assert build_calls == 5

        # Replacing with S13 invalidates cache (no stale S14 data)
        ctrl_a.load_new_config(load_scenario("S13"))
        assert len(ctrl_a._observable_df_cache) == 0
        ctrl_a.step_n(2)
        df_s13 = ctrl_a.get_observable_timeseries_df("pz_1")
        assert len(df_s13) == 2

        # Report generation & cached export remains passive (active events stay active)
        ev_id = ctrl_a.get_operational_events(include_milestones=True)[-1].event_id
        events_before = [e.model_dump() for e in ctrl_a.get_operational_events(include_milestones=True)]
        rep, jb, mb, cb = ctrl_a.get_cached_operational_report_and_exports(ev_id)
        assert rep.event_id == ev_id and jb and mb and cb
        assert [e.model_dump() for e in ctrl_a.get_operational_events(include_milestones=True)] == events_before

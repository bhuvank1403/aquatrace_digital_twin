"""Six dedicated Streamlit control-room views honoring strict operational vs truth isolation."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from aquatrace.evaluation.exporter import (
    export_report_json,
    export_timeseries_csv,
    serialize_scenario_json,
)
from aquatrace.evaluation.metrics import build_timeseries_dataframe
from aquatrace.hydraulics.units import lpm_to_m3_per_day
from aquatrace.schemas.aquifer import AquiferConfig, PrescribedBackgroundTrend
from aquatrace.schemas.wells import PumpingStepEvent, VirtualSensorConfig, WellConfig
from aquatrace.ui.charts import (
    build_fingerprint_figure,
    build_flow_telemetry_figure,
    build_head_comparison_figure,
    build_recovery_figure,
    build_residual_uncertainty_figure,
)
from aquatrace.ui.controls import format_flow_rate
from aquatrace.ui.plot_3d import build_aquifer_3d_figure
from aquatrace.ui.state import DigitalTwinController


def _observable_dataframe(ctrl: DigitalTwinController) -> pd.DataFrame:
    if not ctrl.telemetry_frames:
        return pd.DataFrame()
    return build_timeseries_dataframe(
        point_id=ctrl.selected_point_id,
        telemetry_frames=ctrl.telemetry_frames,
        residual_frames=ctrl.residual_frames,
        detections=[d[ctrl.selected_point_id] for d in ctrl.detection_frames if ctrl.selected_point_id in d],
        ground_truth=None,  # Strictly omits Layer A ground truth from operational charts
    )


def render_overview_view(ctrl: DigitalTwinController, flow_unit: str) -> None:
    st.subheader(f"Scenario Overview — {ctrl.config.name}")
    st.markdown(ctrl.config.description or "Idealized confined-aquifer groundwater digital twin.")

    st.info(
        "**Scientific Scope & Assumptions:** Uses the idealized homogeneous, isotropic, laterally infinite "
        "confined Theis analytical solution with superposition. Positive residuals (`R_head = H_expected - H_observed`) "
        "indicate possible unexplained hydraulic stress—never legal proof of unauthorized extraction. Synthetic telemetry "
        "is independent of hardware prototypes."
    )

    if not ctrl.telemetry_frames:
        st.warning("Simulation is at t = 0.0 (CREATED). Use the sidebar controls (`Step`, `Run +50`, or `Run All`) to generate telemetry.")
        return

    pt_id = ctrl.selected_point_id
    latest_res = ctrl.residual_frames[-1].points.get(pt_id)
    latest_det = ctrl.detection_frames[-1].get(pt_id)
    latest_tf = ctrl.telemetry_frames[-1]

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Detection State", latest_det.state.value if latest_det else "N/A")
    c2.metric(
        "Observed Head",
        f"{latest_res.observed_head_m:.3f} m" if (latest_res and latest_res.observed_head_m is not None) else "UNAVAILABLE",
    )
    c3.metric(
        "Expected Head (Reg.)",
        f"{latest_res.expected_head_m:.3f} m" if (latest_res and latest_res.expected_head_m is not None) else "UNAVAILABLE",
    )
    c4.metric(
        "Residual R_head ± σ",
        (
            f"{latest_res.head_residual_m:+.3f} ± {latest_res.residual_uncertainty_m:.3f} m"
            if (latest_res and latest_res.head_residual_m is not None and latest_res.residual_uncertainty_m is not None)
            else "WITHHELD"
        ),
    )
    c5.metric(
        "Quality Status",
        latest_res.status.value if latest_res else "N/A",
    )

    w_cols = st.columns(max(1, len(ctrl.observable_context.monitored_wells)))
    for col, w in zip(w_cols, ctrl.observable_context.monitored_wells):
        wm = latest_tf.measurements.get(w.well_id)
        rate_str = format_flow_rate(wm.registered_pumping_rate_m3_per_day if wm else None, flow_unit)
        cov_str = wm.registered_volume_coverage if wm else "unavailable"
        col.metric(f"{w.well_id} Registered Flow", rate_str, delta=f"Vol Coverage: {cov_str}")

    if latest_det:
        st.markdown(f"**Latest Evidence Summary ({pt_id}):** {latest_det.evidence.summary}")


def render_configuration_view(ctrl: DigitalTwinController, flow_unit: str) -> None:
    st.subheader("Simulation & Aquifer Configuration")
    st.caption("Parameter changes take effect cleanly upon clicking **Apply & Reset Simulation**.")

    cfg = ctrl.config.model_copy(deep=True)
    with st.form("sim_config_form"):
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("#### Confined Aquifer Parameters")
            t_val = st.number_input("Transmissivity T (m²/day)", min_value=1.0, max_value=5000.0, value=float(cfg.aquifer.transmissivity_m2_per_day))
            s_val = st.number_input("Storativity S (-)", min_value=1e-6, max_value=0.99, value=float(cfg.aquifer.storativity), format="%.6f")
            h0_val = st.number_input("Initial Hydraulic Head H0 (m)", min_value=1.0, max_value=500.0, value=float(cfg.aquifer.initial_head_m))
            b_val = st.number_input("Aquifer Thickness b (m)", min_value=1.0, max_value=500.0, value=float(cfg.aquifer.thickness_m))
            porosity = st.number_input("Optional Effective Porosity n_e (0 = disabled)", min_value=0.0, max_value=1.0, value=float(cfg.aquifer.effective_porosity or 0.0), step=0.05)

        with col_b:
            st.markdown("#### Simulation Timing & Baseline Mode")
            seed_val = st.number_input("Random Seed", min_value=0, max_value=999999, value=int(cfg.random_seed), step=1)
            dur_val = st.number_input("Simulation Duration (days)", min_value=0.1, max_value=30.0, value=float(cfg.duration_days), step=0.25)
            baseline_mode = st.selectbox(
                "Detector Baseline Mode",
                options=["configured_initial_head", "measured_pre_pumping"],
                index=0 if cfg.baseline_mode == "configured_initial_head" else 1,
                help="Explicit selection: configured H0 prior vs causal measured resting average.",
            )
            bg_mode = st.selectbox(
                "Prescribed Background Trend (Non-Recharge)",
                options=["none", "linear", "sinusoidal"],
                index=["none", "linear", "sinusoidal"].index(cfg.background_trend.mode),
            )
            bg_rate = st.number_input("Linear Background Rate (m/day)", value=float(cfg.background_trend.linear_rate_m_per_day), step=0.05)

        st.markdown("#### Monitored & Hidden Simulation Wells (Layer A Setup)")
        new_wells: list[WellConfig] = []
        for idx, w in enumerate(cfg.wells):
            with st.expander(f"Well `{w.well_id}` ({'Registered/Monitored' if w.monitored else 'HIDDEN Layer A Simulation Well'})", expanded=idx < 2):
                wc1, wc2, wc3, wc4 = st.columns(4)
                wx = wc1.number_input(f"X (m)##{w.well_id}", value=float(w.x_m))
                wy = wc2.number_input(f"Y (m)##{w.well_id}", value=float(w.y_m))
                default_q = w.schedule[0].rate_m3_per_day if w.schedule else 0.0
                if flow_unit == "L/min":
                    q_in = wc3.number_input(f"Primary Rate (L/min)##{w.well_id}", min_value=0.0, value=float(default_q * 1000.0 / 1440.0))
                    q_m3d = lpm_to_m3_per_day(q_in)
                else:
                    q_m3d = wc3.number_input(f"Primary Rate (m³/day)##{w.well_id}", min_value=0.0, value=float(default_q))
                raw_t_start = float(w.schedule[0].time_days if w.schedule else 0.1)
                t_start = wc4.number_input(
                    f"Start Time (d)##{w.well_id}",
                    min_value=0.0,
                    max_value=max(0.1, float(dur_val)),
                    value=min(max(0.1, float(dur_val)), max(0.0, raw_t_start)),
                )

                w_copy = w.model_copy(deep=True)
                w_copy.x_m = wx
                w_copy.y_m = wy
                if len(w_copy.schedule) <= 1:
                    w_copy.schedule = [PumpingStepEvent(time_days=t_start, rate_m3_per_day=q_m3d)] if q_m3d > 0 else []
                else:
                    w_copy.schedule[0] = PumpingStepEvent(time_days=t_start, rate_m3_per_day=q_m3d)
                new_wells.append(w_copy)

        st.markdown("#### Piezometer Sensor Quality Settings")
        pz0 = cfg.piezometers[0].model_copy(deep=True)
        pc1, pc2, pc3 = st.columns(3)
        pz0.faults.noise_std = pc1.number_input("Piezometer Noise Std (m)", min_value=0.0, max_value=1.0, value=float(pz0.faults.noise_std), format="%.4f")
        pz0.faults.bias = pc2.number_input("Sensor Bias (m)", min_value=-5.0, max_value=5.0, value=float(pz0.faults.bias))
        pz0.faults.drift_per_day = pc3.number_input("Linear Drift (m/day)", min_value=-5.0, max_value=5.0, value=float(pz0.faults.drift_per_day))
        cfg.piezometers[0] = pz0

        submitted = st.form_submit_button("Apply Configuration & Reset Simulation", type="primary")
        if submitted:
            cfg.aquifer = AquiferConfig(
                transmissivity_m2_per_day=t_val,
                storativity=s_val,
                initial_head_m=h0_val,
                thickness_m=b_val,
                effective_porosity=(porosity if porosity > 0.0 else None),
            )
            cfg.random_seed = int(seed_val)
            cfg.duration_days = float(dur_val)
            cfg.baseline_mode = baseline_mode  # type: ignore[assignment]
            cfg.background_trend = PrescribedBackgroundTrend(
                mode=bg_mode,  # type: ignore[arg-type]
                linear_rate_m_per_day=float(bg_rate),
                amplitude_m=cfg.background_trend.amplitude_m,
                period_days=cfg.background_trend.period_days,
            )
            cfg.wells = new_wells
            ctrl.load_new_config(cfg, fit_ml=True)
            st.success("Configuration applied and simulation reset deterministically.")


def render_3d_view(ctrl: DigitalTwinController, hist_idx: int) -> None:
    st.subheader("3D Confined-Aquifer Potentiometric Visualization")

    c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
    viz_mode_label = c1.radio(
        "Visualization Mode (Strict Isolation)",
        options=["Operational Mode (Registered Only)", "Simulation Ground Truth Mode (Layer A)"],
        index=0,
        horizontal=True,
        key="viz_mode_radio",
    )
    mode = "operational" if viz_mode_label.startswith("Operational") else "simulation_truth"
    vert_exag = c2.slider("Vertical Exaggeration", min_value=1.0, max_value=20.0, value=5.0, step=0.5, key="viz_vert_exag")
    show_layers = c3.checkbox("Illustrative Strata", value=True, key="viz_layers")
    show_darcy = c4.checkbox("Darcy Flux q = -K∇H", value=True, key="viz_darcy")

    show_pore = False
    if ctrl.observable_context.aquifer.effective_porosity is not None:
        show_pore = st.checkbox("Show Average Linear Pore Velocity v = q / n_e (Distinct from Darcy Flux)", value=False, key="viz_pore")

    if mode == "simulation_truth":
        st.error(
            "**SIMULATION GROUND TRUTH MODE (LAYER A):** Displays hidden unmonitored extraction wells and true "
            "simulated potentiometric cones strictly for post-hoc simulation inspection. Unavailable in real monitoring "
            "and strictly isolated from detection inputs."
        )
        field = ctrl.get_3d_field(hist_idx, "simulation_truth") if ctrl.telemetry_frames else None
        fig = build_aquifer_3d_figure(
            field=field,
            mode="simulation_truth",
            observable_context=ctrl.observable_context,
            truth_config=ctrl.config,
            vertical_exaggeration=vert_exag,
            show_illustrative_layers=show_layers,
            show_darcy_flux=show_darcy,
            show_pore_velocity=show_pore,
        )
    else:
        st.success(
            "**OPERATIONAL MODE (OBSERVABLE ONLY):** Potentiometric surface computed strictly from causally "
            "reconstructed registered pumping. Hidden wells are excluded and invisible here."
        )
        field = ctrl.get_3d_field(hist_idx, "operational") if ctrl.telemetry_frames else None
        fig = build_aquifer_3d_figure(
            field=field,
            mode="operational",
            observable_context=ctrl.observable_context,
            truth_config=None,  # Strictly NEVER passes truth_config in Operational Mode
            vertical_exaggeration=vert_exag,
            show_illustrative_layers=show_layers,
            show_darcy_flux=show_darcy,
            show_pore_velocity=show_pore,
        )

    st.plotly_chart(fig, use_container_width=True)
    st.caption(
        "Note: Grid borders show the finite display extent ONLY; the analytical Theis aquifer extends to infinity. "
        "Upper/lower strata plates are illustrative context only and are not individually solved."
    )


def render_sensor_monitoring_view(ctrl: DigitalTwinController, flow_unit: str) -> None:
    st.subheader("Virtual Sensor Monitoring (Layer B Observable Telemetry)")
    if not ctrl.telemetry_frames:
        st.info("Advance the simulation to inspect sensor telemetry and channel validity.")
        return

    df = _observable_dataframe(ctrl)
    pt_id = ctrl.selected_point_id
    st.plotly_chart(build_head_comparison_figure(df, pt_id, include_truth=False), use_container_width=True)

    well_ids = [w.well_id for w in ctrl.observable_context.monitored_wells]
    st.plotly_chart(build_flow_telemetry_figure(df, well_ids, include_truth=False), use_container_width=True)

    latest_tf = ctrl.telemetry_frames[-1]
    st.markdown("#### Latest Per-Channel Availability & Quality")
    rows = []
    for p_id, meas in latest_tf.measurements.items():
        elec = meas.electrical_telemetry
        rows.append(
            {
                "Point": p_id,
                "Kind": meas.point_kind,
                "WL Status": meas.channel_validity.water_level.value,
                "Head (m)": meas.measured_head_m,
                "Flow Status": meas.channel_validity.flow.value,
                "Registered Flow": format_flow_rate(meas.registered_pumping_rate_m3_per_day, flow_unit),
                "Reg. Volume (m³)": meas.registered_cumulative_volume_m3,
                "Vol Coverage": f"{meas.registered_volume_coverage} ({meas.registered_volume_coverage_ratio})" if meas.registered_volume_coverage else "N/A",
                "Synthetic Current (A)": elec.pump_current_a if elec else None,
                "Synthetic Power (kW)": elec.pump_power_kw if elec else None,
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True)
    st.caption("Missing telemetry stays null/None (gaps in charts) and is never silently converted to 0.0. Electrical values are synthetic.")


def render_detection_view(ctrl: DigitalTwinController) -> None:
    st.subheader("Extraction Detection, Residuals, Fingerprinting & Recovery (Layer D)")
    if not ctrl.telemetry_frames:
        st.info("Advance the simulation to observe causal residuals, uncertainty propagation, and detection outputs.")
        return

    pt_id = ctrl.selected_point_id
    df = _observable_dataframe(ctrl)
    st.plotly_chart(build_residual_uncertainty_figure(df, pt_id), use_container_width=True)

    latest_det = ctrl.detection_frames[-1].get(pt_id)
    latest_rec = ctrl.recovery_frames[-1].get(pt_id)
    latest_res = ctrl.residual_frames[-1].points.get(pt_id)

    if latest_det:
        st.markdown("#### Explainable Detection Evidence")
        ev = latest_det.evidence
        sc = ev.method_scores
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("State", latest_det.state.value)
        m2.metric("Physics z (R / σ)", f"{sc.physics_z_score:+.2f}" if sc.physics_z_score is not None else "N/A")
        m3.metric("Robust Stat z", f"{sc.robust_stat_z_score:+.2f}" if sc.robust_stat_z_score is not None else "N/A")
        m4.metric("Isolation Forest Score", f"{sc.isolation_forest_score:+.3f}" if sc.isolation_forest_score is not None else "UNAVAILABLE")
        st.caption(f"ML Detector Status: `{ctrl.ml_status}`")

        st.markdown(f"**Summary:** {ev.summary}")
        if ev.alternative_explanations:
            st.markdown("**Alternative Physical Explanations Considered:**")
            for alt in ev.alternative_explanations:
                st.markdown(f"- {alt}")
        if latest_res and latest_res.uncertainty_breakdown:
            bd = latest_res.uncertainty_breakdown
            st.caption(
                f"1-sigma Breakdown (m): σ_T={bd.transmissivity_std_m:.4f}, σ_S={bd.storativity_std_m:.4f}, "
                f"σ_Q={bd.flow_std_m:.4f}, σ_H0={bd.baseline_head_std_m:.4f}, σ_struct={bd.structural_std_m:.4f}, "
                f"σ_cov={bd.coverage_and_quality_std_m:.4f}, σ_obs={bd.observed_head_std_m or 0.0:.4f}"
            )

    col_fp, col_rec = st.columns(2)
    with col_fp:
        st.plotly_chart(build_fingerprint_figure(df, ctrl.fingerprint_engine.fingerprint), use_container_width=True)
    with col_rec:
        st.plotly_chart(build_recovery_figure(latest_rec), use_container_width=True)
        if latest_rec and latest_rec.forecast_available:
            rec_pct_str = (
                f"{latest_rec.recovery_percentage:.1f}%"
                if latest_rec.recovery_percentage is not None
                else "Unavailable (cessation reference absent/negligible)"
            )
            t50_str = f"{latest_rec.time_to_50pct_days:.3f} d" if latest_rec.time_to_50pct_days is not None else "N/A"
            t80_str = f"{latest_rec.time_to_80pct_days:.3f} d" if latest_rec.time_to_80pct_days is not None else "N/A"
            t90_str = f"{latest_rec.time_to_90pct_days:.3f} d" if latest_rec.time_to_90pct_days is not None else "N/A"
            st.caption(f"Recovery %: {rec_pct_str} | t50={t50_str}, t80={t80_str}, t90={t90_str}")
        elif latest_rec:
            rec_pct_str = (
                f"{latest_rec.recovery_percentage:.1f}%"
                if latest_rec.recovery_percentage is not None
                else "Not computable"
            )
            st.caption(f"Recovery Phase: {latest_rec.phase.value} | Recovery %: {rec_pct_str} | Forecast unavailable")


def render_evaluation_view(ctrl: DigitalTwinController) -> None:
    st.subheader("Post-Hoc Ground-Truth Evaluation & Export (Layer E)")
    st.warning(
        "**LAYER E POST-HOC EVALUATION ONLY:** Compares completed detector decisions against privileged Layer A simulation truth. "
        "None of these fields ever enter Layer C feature extraction or Layer D detection."
    )
    if not ctrl.telemetry_frames:
        st.info("Run the simulation before reviewing post-hoc evaluation and exports.")
        return

    pt_id = ctrl.selected_point_id
    eval_summary, bench_df = ctrl.compute_post_hoc_evaluation(pt_id)
    gt_hist = ctrl.session.get_ground_truth_history()

    df_full = build_timeseries_dataframe(
        point_id=pt_id,
        telemetry_frames=ctrl.telemetry_frames,
        residual_frames=ctrl.residual_frames,
        detections=[d[pt_id] for d in ctrl.detection_frames if pt_id in d],
        ground_truth=gt_hist,
    )

    if eval_summary:
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("Precision", f"{eval_summary['precision']:.3f}" if eval_summary["precision"] is not None else "N/A (No Pos)")
        e2.metric("Recall", f"{eval_summary['recall']:.3f}" if eval_summary["recall"] is not None else "N/A (No GT Pos)")
        e3.metric("False Positive Rate", f"{eval_summary['false_positive_rate']:.4f}")
        e4.metric(
            "Detection Latency",
            f"{eval_summary['detection_latency_days']:.4f} d" if eval_summary["detection_latency_days"] is not None else "N/A",
        )

    if bench_df is not None:
        st.markdown("#### Detection Method Comparison (Simulation Benchmark)")
        st.dataframe(bench_df, use_container_width=True)

    st.plotly_chart(build_head_comparison_figure(df_full, pt_id, include_truth=True), use_container_width=True)
    well_ids = [w.well_id for w in ctrl.observable_context.monitored_wells]
    st.plotly_chart(build_flow_telemetry_figure(df_full, well_ids, include_truth=True), use_container_width=True)

    st.markdown("#### Export Artifacts")
    d1, d2, d3 = st.columns(3)
    d1.download_button(
        "Download Full Timeseries CSV",
        data=export_timeseries_csv(df_full),
        file_name=f"{ctrl.scenario_id}_simulation_timeseries.csv",
        mime="text/csv",
    )
    latest_ev = ctrl.detection_frames[-1][pt_id].evidence.model_dump() if pt_id in ctrl.detection_frames[-1] else {}
    d2.download_button(
        "Download Evaluation Report JSON",
        data=export_report_json(ctrl.scenario_id, ctrl.observable_context.baseline_mode, eval_summary or {}, latest_ev),
        file_name=f"{ctrl.scenario_id}_evaluation_report.json",
        mime="application/json",
    )
    d3.download_button(
        "Download Scenario Config JSON",
        data=serialize_scenario_json(ctrl.config),
        file_name=f"{ctrl.scenario_id}_config.json",
        mime="application/json",
    )

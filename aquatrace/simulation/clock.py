"""Deterministic simulation clock decoupled from wall-clock and Streamlit reruns."""

from __future__ import annotations

import math
from enum import Enum


class ClockState(str, Enum):
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"


class SimulationClock:
    """Discrete deterministic simulation clock progressing strictly via explicit step commands."""

    def __init__(self, duration_days: float, timestep_days: float) -> None:
        if not math.isfinite(duration_days) or duration_days <= 0.0:
            raise ValueError(f"duration_days must be finite and > 0, got {duration_days!r}")
        if not math.isfinite(timestep_days) or timestep_days <= 0.0:
            raise ValueError(f"timestep_days must be finite and > 0, got {timestep_days!r}")
        if timestep_days > duration_days:
            raise ValueError("timestep_days must be <= duration_days.")

        self.duration_days = float(duration_days)
        self.timestep_days = float(timestep_days)
        self.total_steps = int(math.floor((self.duration_days / self.timestep_days) + 1e-9)) + 1
        self.reset()

    def reset(self) -> None:
        self.state = ClockState.CREATED
        self.current_step_index = -1
        self.current_time_days = 0.0

    def start(self) -> None:
        if self.state == ClockState.COMPLETED:
            return
        self.state = ClockState.RUNNING

    def pause(self) -> None:
        if self.state == ClockState.RUNNING:
            self.state = ClockState.PAUSED

    def resume(self) -> None:
        if self.state == ClockState.PAUSED:
            self.state = ClockState.RUNNING

    def has_next(self) -> bool:
        return (self.current_step_index + 1) < self.total_steps

    def advance_step(self) -> tuple[int, float]:
        """Advance exactly one discrete simulation step."""
        if not self.has_next():
            self.state = ClockState.COMPLETED
            raise StopIteration("Simulation clock has reached the configured duration.")

        if self.state == ClockState.CREATED:
            self.state = ClockState.RUNNING

        self.current_step_index += 1
        t = min(self.duration_days, round(self.current_step_index * self.timestep_days, 12))
        self.current_time_days = float(t)

        if not self.has_next():
            self.state = ClockState.COMPLETED
        return self.current_step_index, self.current_time_days

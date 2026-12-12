"""Virtual sensor suite exports."""

from aquatrace.sensors.base import VirtualSensorChannel, derive_sensor_seed
from aquatrace.sensors.channels import MonitoredWellSensorSuite, PiezometerSensorSuite

__all__ = [
    "MonitoredWellSensorSuite",
    "PiezometerSensorSuite",
    "VirtualSensorChannel",
    "derive_sensor_seed",
]

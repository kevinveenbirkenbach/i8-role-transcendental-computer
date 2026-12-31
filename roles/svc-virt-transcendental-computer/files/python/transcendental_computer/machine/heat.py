import collections
import contextlib
import statistics
import time
from pathlib import Path

READINGS, PAUSE = 5, 1
SENSORS = ("x86_pkg_temp", "cpu-thermal", "cpu_thermal")
AMD, CORRECTED = "k10temp", "Tdie"
HEAT = Path("/sys/class")


def word(path):
    return path.read_text(encoding="utf-8").strip()


def amd(chip):
    """
    Args:
        chip: the folder of the sensor in a processor of AMD.

    Returns:
        The file with its heat. Some models add degrees to the first value to steer the fan, and only they name a corrected one.
    """
    corrected = (
        each.with_name(each.name.replace("label", "input"))
        for each in chip.glob("temp*_label")
        if word(each) == CORRECTED
    )
    return next(corrected, chip / "temp1_input")


def named(files, names):
    """
    Args:
        files: each says what the device beside it is called.
        names: of the devices that are looked for.

    Returns:
        The files of these devices. Another device may go away while they are read.
    """
    found = []
    for each in files:
        with contextlib.suppress(OSError):
            if word(each) in names:
                found.append(each)
    return found


def degrees(sensors):
    """
    Args:
        sensors: the folder in which the kernel sorts its devices, heat sensors among them.

    Returns:
        How hot the processor is at this moment, or nothing without a sensor.
    """
    zones = sensors.glob("thermal/thermal_zone*/type")
    chips = sensors.glob("hwmon/hwmon*/name")
    found = [each.with_name("temp") for each in named(zones, SENSORS)]
    found += [amd(each.parent) for each in named(chips, (AMD,))]
    return max((int(word(each)) // 1000 for each in found), default=None)


def heat(sensors):
    """
    Args:
        sensors: the folder in which the kernel sorts its devices, heat sensors among them.

    Returns:
        How hot the processor is: the middle one of some readings, because it jumps. Nothing without a sensor.
    """
    readings = []
    for _ in range(READINGS):
        now = degrees(sensors)
        if now is None:
            return None
        readings.append(now)
        time.sleep(PAUSE)
    return statistics.median(readings)


class Guard:
    def __init__(self, sensors, stop, go_on):
        """
        Args:
            sensors: the folder in which the kernel sorts its devices, heat sensors among them.
            stop: degrees at which all work stands still.
            go_on: degrees at which it goes on.
        """
        self.sensors, self.stop, self.go_on = sensors, stop, go_on
        self.readings, self.next, self.hot = (
            collections.deque(maxlen=READINGS),
            0,
            False,
        )

    def middle(self):
        """Returns: how hot the processor was in the last seconds, or nothing without a sensor."""
        return statistics.median(self.readings) if self.readings else None

    def too_hot(self):
        """Returns: whether the work has to stand still; reads the sensors once per second at most."""
        if time.monotonic() < self.next:
            return self.hot
        self.next = time.monotonic() + PAUSE
        now = degrees(self.sensors)
        if now is not None:
            self.readings.append(now)
            self.hot = self.middle() > (self.go_on if self.hot else self.stop)
        return self.hot

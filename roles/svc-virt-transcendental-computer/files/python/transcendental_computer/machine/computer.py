import collections
import json
import re
import shutil
import statistics
import subprocess
import time
from pathlib import Path

from transcendental_computer.machine.box import docker

READINGS, PAUSE = 5, 1
SENSORS = ("x86_pkg_temp", "cpu-thermal", "cpu_thermal")
AMD, CORRECTED = "k10temp", "Tdie"
CARD = (
    "nvidia-smi",
    "--query-gpu=utilization.gpu,memory.free",
    "--format=csv,noheader,nounits",
)
MEMINFO, HEAT = Path("/proc/meminfo"), Path("/sys/class")


def memory(text):
    """
    Args:
        text: what /proc/meminfo says.

    Returns:
        How much of the memory is free, in percent.
    """
    size = {
        name: int(value)
        for name, value in re.findall(r"^(\w+): +(\d+) kB$", text, re.MULTILINE)
    }
    return 100 * size["MemAvailable"] // size["MemTotal"]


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


def degrees(sensors):
    """
    Args:
        sensors: the folder in which the kernel sorts its devices, heat sensors among them.

    Returns:
        How hot the processor is at this moment, or nothing without a sensor.
    """
    zones = sensors.glob("thermal/thermal_zone*/type")
    chips = sensors.glob("hwmon/hwmon*/name")
    found = [each.with_name("temp") for each in zones if word(each) in SENSORS]
    found += [amd(each.parent) for each in chips if word(each) == AMD]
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

    def too_hot(self):
        """Returns: whether the work has to stand still; reads the sensors once per second at most."""
        if time.monotonic() < self.next:
            return self.hot
        self.next = time.monotonic() + PAUSE
        now = degrees(self.sensors)
        if now is not None:
            self.readings.append(now)
            middle = statistics.median(self.readings)
            self.hot = middle > (self.go_on if self.hot else self.stop)
        return self.hot


def card_answer():
    """
    Returns:
        How busy the graphics card is and how much of its memory is free, or nothing without a card.
    """
    if not shutil.which(CARD[0]):
        return None
    answer = subprocess.run(
        CARD, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False
    )
    lines = answer.stdout.splitlines()
    if (
        answer.returncode
        or not lines
        or not re.fullmatch(r"\d+, *\d+", lines[0].strip())
    ):
        return None
    used, free = lines[0].split(",")
    return int(used), int(free)


def has_card():
    """Returns: whether a box can get a graphics card on this computer."""
    if card_answer() is None:
        return False
    answer = docker("info", "--format={{json .}}")
    said = (
        json.loads(answer.stdout)
        if not answer.returncode and answer.stdout.strip()
        else {}
    )
    devices = [each.get("ID", "") for each in said.get("DiscoveredDevices") or []]
    return "nvidia" in (said.get("Runtimes") or {}) or any(
        each.startswith("nvidia.com/gpu") for each in devices
    )


def card_busy(checks):
    """
    Args:
        checks: name what must be free; a missing one is not looked at.

    Returns:
        Why the graphics card has no room for work, or nothing.
    """
    if not checks.keys() & {"card_percent", "card_megabytes"}:
        return ""
    answer = card_answer()
    if answer is None:
        return ""
    used, free = answer
    too_busy = "card_percent" in checks and used > checks["card_percent"]
    too_full = "card_megabytes" in checks and free < checks["card_megabytes"]
    return (
        f"the graphics card is busy ({used} % used, {free} MB free)"
        if too_busy or too_full
        else ""
    )


def disk_missing(settings):
    """
    Args:
        settings: name how much of the disk must be free, or do not look at it.

    Returns:
        How many bytes must go before the disk has room for work.
    """
    if "disk_gigabytes" not in settings.checks:
        return 0
    free = shutil.disk_usage(settings.folder).free
    return max(0, settings.checks["disk_gigabytes"] * 10**9 - free)


def reason_to_wait(settings):
    """
    Args:
        settings: name what must be free in the chosen mode; only that is looked at.

    Returns:
        Why no work begins at this moment, or nothing.
    """
    checks = settings.checks
    if "memory_percent" in checks:
        free = memory(MEMINFO.read_text(encoding="utf-8"))
        if free < checks["memory_percent"]:
            return f"only {free} % of the memory are free"
    if missing := disk_missing(settings):
        disk = checks["disk_gigabytes"] - missing / 10**9
        return f"only {int(disk)} GB of the disk are free"
    if busy := card_busy(checks):
        return busy
    limits, hot = [settings.stop_degrees], heat(HEAT)
    if "degrees" in checks:
        limits.append(checks["degrees"])
    return (
        f"the processor is {hot} degrees hot"
        if hot is not None and hot > min(limits)
        else ""
    )


class Computer:
    def __init__(self, settings):
        """
        Args:
            settings: of this computer.
        """
        self.settings = settings
        self.guard = Guard(HEAT, settings.stop_degrees, settings.go_on_degrees)

    def wait(self):
        """Returns: why no work begins at this moment, or nothing."""
        return reason_to_wait(self.settings)

    def disk_missing(self):
        """Returns: how many bytes must go before the disk has room for work."""
        return disk_missing(self.settings)

    @staticmethod
    def has_card():
        """Returns: whether a box can get a graphics card."""
        return has_card()

    def too_hot(self):
        """Returns: whether a running box has to stand still."""
        return self.guard.too_hot()

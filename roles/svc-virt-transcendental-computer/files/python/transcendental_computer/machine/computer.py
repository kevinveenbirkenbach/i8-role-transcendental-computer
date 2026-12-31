import collections
import dataclasses
import os
import re
import shutil
import time
from pathlib import Path

from transcendental_computer.machine import card as graphics
from transcendental_computer.machine.heat import HEAT, PAUSE, Guard, heat
from transcendental_computer.orders.answers import say
from transcendental_computer.settings import SettingsError, load

MEMINFO = Path("/proc/meminfo")
CLOCK, TIMES, IDLE = Path("/proc/stat"), slice(1, 9), slice(3, 5)
TAKEN = "all places are taken"
NEW = "the last box has to show first how much it needs"
PAUSED = "its owner paused all work"
COOLS = "the processor cools down"
MEMORY_KEPT = "the orders that work may still need the rest of the memory"
DISK_KEPT = "the orders that work may still need the rest of the disk"
KIBIBYTE = 2**10


@dataclasses.dataclass(frozen=True)
class Kept:
    """
    Args:
        own: how many bytes of memory the box may take that wants to begin.
        memory: how many bytes the boxes that work may still take, nothing when they all belong to the same order as this one.
        disk: how many bytes the other orders that work may still write.
    """

    own: int
    memory: int
    disk: int


def sizes(text):
    """
    Args:
        text: what /proc/meminfo says.

    Returns:
        Each size in it, by name.
    """
    found = re.findall(r"^(\w+): +(\d+) kB$", text, re.MULTILINE)
    return {name: int(value) for name, value in found}


def memory(text):
    """
    Args:
        text: what /proc/meminfo says.

    Returns:
        How much of the memory is free, in percent.
    """
    size = sizes(text)
    return 100 * size["MemAvailable"] // size["MemTotal"]


def swap(text):
    """
    Args:
        text: what /proc/meminfo says.

    Returns:
        How much of the swap is used, in percent. Without a swap nothing of it is used.
    """
    size = sizes(text)
    used = size["SwapTotal"] - size["SwapFree"]
    return 100 * used // max(size["SwapTotal"], 1)


def idle_cores(before, after, cores):
    """
    Args:
        before: what /proc/stat said.
        after: what it says some seconds later.
        cores: how many the processor has.

    Returns:
        How many of them had nothing to do in between.
    """
    old, new = (
        [int(each) for each in text.splitlines()[0].split()[TIMES]]
        for text in (before, after)
    )
    spent = [late - early for early, late in zip(old, new, strict=True)]
    return cores * sum(spent[IDLE]) / max(sum(spent), 1)


def available():
    """Returns: how many cores a program gets at most on this computer."""
    return len(os.sched_getaffinity(0))


def resting(settings, hour):
    """
    Args:
        settings: say between which hours no box begins; the same hour twice means never.
        hour: of this moment.

    Returns:
        Whether the computer rests now.
    """
    begin, end = settings.from_hour, settings.until_hour
    if begin <= end:
        return begin <= hour < end
    return hour >= begin or hour < end


class Load:
    def __init__(self, clock):
        """
        Args:
            clock: the file in which the kernel counts what the processor did.
        """
        self.clock, self.seen = clock, collections.deque()

    def begin(self):
        """Returns: nothing; a box began, so only what is measured from now on counts."""
        self.seen.clear()
        self.idle(0)

    def idle(self, seconds):
        """
        Args:
            seconds: how long the measured time must be.

        Returns:
            How many cores had nothing to do in the last seconds, or nothing when too few of them passed since the last box began.
        """
        now, text = time.monotonic(), self.clock.read_text(encoding="utf-8")
        self.seen.append((now, text))
        while len(self.seen) > 1 and self.seen[1][0] <= now - seconds:
            self.seen.popleft()
        since, before = self.seen[0]
        if now - since < seconds:
            return None
        return idle_cores(before, text, os.cpu_count())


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


def memory_short(checks):
    """
    Args:
        checks: name what must be free; a missing one is not looked at.

    Returns:
        Why the memory has no room for work, or nothing.
    """
    if "memory_percent" in checks:
        free = memory(MEMINFO.read_text(encoding="utf-8"))
        if free < checks["memory_percent"]:
            return f"only {free} % of the memory are free"
    return ""


def disk_short(settings):
    """
    Args:
        settings: name how much of the disk must be free, or do not look at it.

    Returns:
        Why the disk has no room for work, or nothing.
    """
    missing = disk_missing(settings)
    if not missing:
        return ""
    disk = settings.checks["disk_gigabytes"] - missing / 10**9
    return f"only {int(disk)} GB of the disk are free"


def too_warm(settings, hot):
    """
    Args:
        settings: name how hot the processor may be when work begins.
        hot: how hot it is, or nothing without a sensor.

    Returns:
        Why it is too hot for work, or nothing.
    """
    limits = [settings.stop_degrees]
    if "degrees" in settings.checks:
        limits.append(settings.checks["degrees"])
    if hot is None or hot <= min(limits):
        return ""
    return f"the processor is {hot} degrees hot"


def reason_to_wait(settings):
    """
    Args:
        settings: name what must be free in the chosen mode; only that is looked at.

    Returns:
        Why no work begins at this moment, or nothing.
    """
    return (
        memory_short(settings.checks)
        or disk_short(settings)
        or graphics.card_busy(settings.checks, "card_percent")
        or too_warm(settings, heat(HEAT))
    )


def cores_short(checks, idle):
    """
    Args:
        checks: name what must be free; a missing one is not looked at.
        idle: how many cores had nothing to do, or nothing when that is not known yet.

    Returns:
        Why the processor has no room for one more box, or nothing.
    """
    if idle is None:
        return NEW
    if "free_cores" in checks and idle < checks["free_cores"]:
        return f"only {idle:.1f} cores are free"
    return ""


def swap_full(checks):
    """
    Args:
        checks: name what must be free; a missing one is not looked at.

    Returns:
        Why the swap has no room for one more box, or nothing.
    """
    if "swap_percent" in checks:
        used = swap(MEMINFO.read_text(encoding="utf-8"))
        if used > checks["swap_percent"]:
            return f"{used} % of the swap are used"
    return ""


def promised(settings, kept):
    """
    Args:
        settings: name what must be free in the chosen mode; only that is looked at.
        kept: what others may still take.

    Returns:
        Why one more box could take something from another order, or nothing.
    """
    checks, size = settings.checks, sizes(MEMINFO.read_text(encoding="utf-8"))
    if "memory_percent" in checks and kept.memory:
        least = KIBIBYTE * size["MemTotal"] * checks["memory_percent"] / 100
        free = KIBIBYTE * size["MemAvailable"] - kept.memory
        if free < max(least, kept.own):
            return MEMORY_KEPT
    if "disk_gigabytes" in checks and kept.disk:
        free = shutil.disk_usage(settings.folder).free - kept.disk
        if free < checks["disk_gigabytes"] * 10**9:
            return DISK_KEPT
    return ""


def reason_against_more(settings, idle, hot):
    """
    Args:
        settings: name what must be free in the chosen mode; only that is looked at.
        idle: how many cores had nothing to do since the last box began, or nothing when that is not known yet.
        hot: how hot the processor is, or nothing without a sensor.

    Returns:
        Why no further box begins beside the others at this moment, or nothing.
    """
    return (
        cores_short(settings.checks, idle)
        or memory_short(settings.checks)
        or swap_full(settings.checks)
        or disk_short(settings)
        or too_warm(settings, hot)
        or graphics.card_busy(settings.checks, "card_percent_beside")
    )


class Computer:
    def __init__(self, settings, home):
        """
        Args:
            settings: of this computer.
            home: the folder of the settings; they are read again and again, so that a change counts at once.
        """
        self.settings, self.home, self.fault = settings, home, ""
        self.guard = Guard(HEAT, settings.stop_degrees, settings.go_on_degrees)
        self.load, self.next, self.full = Load(CLOCK), 0, ""
        self.view = Load(CLOCK)

    def refresh(self):
        """
        Returns:
            Nothing; the settings are those of this moment. While the file is damaged the last good ones count. Another folder counts only after a restart.
        """
        try:
            new, fault = load(self.home), ""
        except SettingsError as error:
            new, fault = self.settings, f"the settings stay as they were: {error}"
        if new.folder != self.settings.folder:
            fault = "another folder counts only after a restart"
            new = dataclasses.replace(new, folder=self.settings.folder)
        if fault and fault != self.fault:
            say(fault)
        self.settings, self.fault = new, fault
        self.guard.stop, self.guard.go_on = new.stop_degrees, new.go_on_degrees

    def use(self, card):
        """
        Args:
            card: whether the graphics card is asked too. Without work it may sleep.

        Returns:
            How much of this computer is in use at this moment, by this program and by all others.
        """
        text = MEMINFO.read_text(encoding="utf-8")
        cores = os.cpu_count()
        idle = self.view.idle(self.settings.look_seconds)
        answer = graphics.card_answer() if card else None
        return {
            "cores": cores,
            "cores_in_use": None if idle is None else round(cores - idle, 1),
            "cores_for_boxes": self.cores(),
            "memory_percent_in_use": 100 - memory(text),
            "swap_percent_in_use": swap(text),
            "disk_gigabytes_free": shutil.disk_usage(self.settings.folder).free
            // 10**9,
            "degrees": self.guard.middle(),
            "graphics_card": answer
            and {"percent_in_use": answer[0], "megabytes_free": answer[1]},
        }

    def rests(self):
        """Returns: why no box may begin at this moment, whatever is free, or nothing."""
        if self.settings.pause:
            return PAUSED
        if resting(self.settings, time.localtime().tm_hour):
            return f"it rests until {self.settings.until_hour} o'clock"
        return ""

    def stands_still(self):
        """
        Returns:
            Why every box has to stand still at this moment, or nothing. When they go on, their load has to show anew.
        """
        hot = self.guard.too_hot()
        still = PAUSED if self.settings.pause else COOLS if hot else ""
        if still:
            self.begun()
        return still

    def wait(self):
        """Returns: why no work begins at this moment, or nothing."""
        return self.rests() or reason_to_wait(self.settings)

    def cores(self):
        """Returns: how many cores all boxes may use together."""
        return min(self.settings.cores, available())

    def begun(self):
        """Returns: nothing; a box began or goes on, and its load has to show before the next one."""
        self.load.begin()
        self.full, self.next = NEW, time.monotonic() + PAUSE

    def beside(self, many, kept):
        """
        Args:
            many: how many boxes work already. The computer is measured again when it is time for that.
            kept: what others may still take. It is looked at each time, because each order has its own.

        Returns:
            Why no further box begins beside them at this moment, or nothing.
        """
        if rest := self.rests():
            return rest
        if self.guard.hot:
            return COOLS
        if many >= min(self.settings.at_once, self.cores()):
            return TAKEN
        if time.monotonic() >= self.next:
            self.next = time.monotonic() + self.settings.look_seconds
            idle = self.load.idle(self.settings.settle_seconds)
            self.full = reason_against_more(self.settings, idle, self.guard.middle())
        return self.full or promised(self.settings, kept)

    def disk_missing(self):
        """Returns: how many bytes must go before the disk has room for work."""
        return disk_missing(self.settings)

    @staticmethod
    def has_card():
        """Returns: whether a box can get a graphics card."""
        return graphics.has_card()

import re
from dataclasses import dataclass, field

from transcendental_computer.settings import MODES

HARDEST, COOLEST = 97, 40
NUMBER = re.compile(r"[0-9]{1,9}")
BOXES = "boxes."


class Refused(Exception):
    pass


@dataclass(frozen=True)
class Limit:
    about: str
    unit: str = ""
    least: int | None = None
    most: int | None = None
    choices: dict = field(default_factory=dict)

    def value(self, name, word):
        """
        Args:
            name: of the setting.
            word: what it shall be, as it was typed.

        Returns:
            The value for the settings file.
        """
        if self.choices:
            if word not in self.choices:
                raise Refused(f"{name} must be {' or '.join(self.choices)}")
            return self.choices[word]
        if not NUMBER.fullmatch(word) or not self.least <= int(word) <= self.most:
            raise Refused(
                f"{name} must be a whole number from {self.least} to {self.most} ({self.unit})"
            )
        return int(word)

    def shown(self, name, value):
        """
        Args:
            name: of the setting.
            value: that stands in the settings file, or nothing.

        Returns:
            What the hub needs to draw a control for it. More cores or boxes than the computer has count as all of them.
        """
        if self.choices:
            word = next(
                (each for each in self.choices if self.choices[each] == value), None
            )
            return {
                "value": word,
                "choices": list(self.choices),
                "unit": self.unit,
                "about": self.about,
            }
        if value is not None and name.startswith(BOXES):
            value = min(value, self.most)
        return {
            "value": value,
            "least": self.least,
            "most": self.most,
            "unit": self.unit,
            "about": self.about,
        }


def limits(values, cores):
    """
    Args:
        values: what stands in the settings file.
        cores: how many cores this computer has.

    Returns:
        For each setting that can be changed from outside its limits. Every other one is changed in the file by the owner alone.
    """
    checks = {
        f"{mode}.{name}": limit
        for mode, names in checked(cores).items()
        for name, limit in names.items()
    }
    return whole(values) | boxes(cores) | checks


def whole(values):
    """
    Args:
        values: what stands in the settings file; the two heat limits keep their distance.

    Returns:
        The limits of all settings that count for the whole computer.
    """
    stop, go_on = values["stop_degrees"], values["go_on_degrees"]
    hour = ("o'clock", 0, 23)
    return {
        "mode": Limit(
            "polite lets the work wait while you need the computer, always is for a server",
            choices={mode: mode for mode in MODES},
        ),
        "rest.pause": Limit(
            "yes lets every box stand still and begins none until it is no again",
            choices={"no": False, "yes": True},
        ),
        "rest.from_hour": Limit(
            "From this hour on, by the clock of the computer, no box begins; those that work end their piece",
            *hour,
        ),
        "rest.until_hour": Limit(
            "At this hour boxes begin again; the same hour as from_hour means no rest",
            *hour,
        ),
        "stop_degrees": Limit(
            "Above this heat of the processor every box stands still, in both modes",
            "degrees Celsius",
            max(go_on, COOLEST) + 1,
            HARDEST,
        ),
        "go_on_degrees": Limit(
            "At this heat the boxes go on after they stood still",
            "degrees Celsius",
            COOLEST,
            min(stop, HARDEST) - 1,
        ),
    }


def boxes(cores):
    return {
        "boxes.at_once": Limit(
            "How many boxes work at the same time at most", "boxes", 1, cores
        ),
        "boxes.cores": Limit(
            "How many cores all boxes get together", "cores", 1, cores
        ),
        "boxes.order_cores": Limit(
            "How many cores the boxes of one order get together", "cores", 1, cores
        ),
        "boxes.settle_seconds": Limit(
            "How long the last box shows its load before one more may begin",
            "seconds",
            1,
            600,
        ),
    }


def checked(cores):
    """
    Args:
        cores: how many cores this computer has.

    Returns:
        For each mode the limits of what must be free in it.
    """
    both = {
        "memory_percent": Limit(
            "No box begins while less of the memory is free", "percent", 1, 95
        ),
        "disk_gigabytes": Limit(
            "No box begins while less of the disk is free", "gigabytes", 1, 100_000
        ),
        "free_cores": Limit(
            "No further box begins while fewer cores have nothing to do",
            "cores",
            1,
            cores,
        ),
    }
    polite = {
        "degrees": Limit(
            "No box begins while the processor is hotter",
            "degrees Celsius",
            COOLEST,
            HARDEST,
        ),
        "swap_percent": Limit(
            "No further box begins while more of the swap is used", "percent", 1, 100
        ),
        "card_percent": Limit(
            "The first box waits while the graphics card is busier", "percent", 1, 100
        ),
        "card_percent_beside": Limit(
            "No further box begins while the graphics card is busier",
            "percent",
            1,
            100,
        ),
        "card_megabytes": Limit(
            "No box begins while less memory of the graphics card is free",
            "megabytes",
            1,
            1_000_000,
        ),
    }
    return {"polite": both | polite, "always": both}

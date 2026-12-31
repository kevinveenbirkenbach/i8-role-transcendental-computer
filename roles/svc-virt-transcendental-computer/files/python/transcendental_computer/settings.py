import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

GIGABYTE, KILOBYTE = 10**9, 10**3
FILE, MARK = "settings.toml", ".transcendental-computer"
MODES = ("polite", "always")
NUMBERS = {
    "": (
        "look_seconds",
        "grace_seconds",
        "fault_minutes",
        "incomplete_minutes",
        "keep_days",
        "log_kilobytes",
        "stop_degrees",
        "go_on_degrees",
    ),
    "order": ("files", "gigabytes"),
    "sender": ("orders", "files", "gigabytes", "connections"),
    "boxes": ("at_once", "cores", "order_cores", "settle_seconds"),
}
REST, TASK = "rest", "task"
IMAGE = re.compile(r"[a-z0-9][A-Za-z0-9._:/@-]{0,254}")
HOURS = ("from_hour", "until_hour")
CHECKS = (
    "memory_percent",
    "disk_gigabytes",
    "degrees",
    "card_percent",
    "card_megabytes",
    "free_cores",
    "swap_percent",
    "card_percent_beside",
)


class SettingsError(Exception):
    pass


@dataclass(frozen=True)
class Settings:
    folder: Path
    mode: str
    look_seconds: int
    grace_seconds: int
    fault_seconds: int
    incomplete_seconds: int
    keep_days: int
    log_bytes: int
    stop_degrees: int
    go_on_degrees: int
    order_files: int
    order_bytes: int
    sender_orders: int
    sender_files: int
    sender_bytes: int
    sender_connections: int
    at_once: int
    cores: int
    order_cores: int
    settle_seconds: int
    pause: bool
    from_hour: int
    until_hour: int
    task_image: str
    checks: dict

    @property
    def order_most(self):
        return self.order_files, self.order_bytes

    @property
    def senders(self):
        return self.folder / "senders"

    @property
    def work(self):
        return self.folder / "work"

    @property
    def owned(self):
        """Returns: whether this program made the folder."""
        return (self.folder / MARK).is_file()

    def claim(self):
        if self.owned:
            return
        if self.folder.exists() and any(self.folder.iterdir()):
            raise SettingsError(
                f"{self.folder} holds other files already. Name a new or an empty folder in {FILE}"
            )
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / MARK).touch()


def numbers(table, names, where):
    """
    Args:
        table: one table of the settings.
        names: the numbers it must hold.
        where: its name, for the sentence of a fault.

    Returns:
        The numbers, by name.
    """
    found = {}
    for name in names:
        value = table.get(name)
        if type(value) is not int or value < 1:
            raise SettingsError(f"{where}{name} must be a whole number above 0")
        found[name] = value
    return found


def rest_of(table):
    """
    Args:
        table: says whether all work stands still, and between which hours no box begins.

    Returns:
        The same, checked.
    """
    if table.keys() != {"pause", *HOURS}:
        raise SettingsError(f"[{REST}] must hold pause, {' and '.join(HOURS)}")
    if type(table["pause"]) is not bool:
        raise SettingsError(f"{REST}.pause must be true or false")
    for name in HOURS:
        if type(table[name]) is not int or not 0 <= table[name] <= 23:
            raise SettingsError(f"{REST}.{name} must be an hour from 0 to 23")
    return table


def image_of(table):
    """
    Args:
        table: names the image in which commands of a sender run.

    Returns:
        The image, or nothing: then no sender can order one.
    """
    image = table.get("image")
    if table.keys() != {"image"} or not isinstance(image, str):
        raise SettingsError(f"[{TASK}] must hold image, a name in quotes")
    if image and not IMAGE.fullmatch(image):
        raise SettingsError(f"{TASK}.image must be the name of an image, or empty")
    return image


def table_of(paper, name):
    table = paper.get(name)
    if not isinstance(table, dict):
        raise SettingsError(f"the table [{name}] is missing")
    return table


def load(home):
    """
    Args:
        home: the folder that holds the settings.

    Returns:
        The settings, every one checked.
    """
    path = home / FILE
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        raise SettingsError(f"{path} cannot be read: {error}") from error
    return parse(text, path)


def parse(text, path):
    """
    Args:
        text: of the settings.
        path: of their file, for the sentence of a fault.

    Returns:
        The settings, every one checked.
    """
    try:
        paper = tomllib.loads(text)
    except ValueError as error:
        raise SettingsError(f"{path} cannot be read: {error}") from error
    folder, mode = paper.get("folder"), paper.get("mode")
    if not isinstance(folder, str) or not folder.startswith("/"):
        raise SettingsError("folder must be a whole path")
    if Path(folder).resolve() != Path(folder):
        raise SettingsError(
            f"folder must be a path without links: {Path(folder).resolve()}"
        )
    if mode not in MODES:
        raise SettingsError(f"mode must be one of {', '.join(MODES)}")
    known = {"folder", "mode", REST, TASK, *MODES, *NUMBERS, *NUMBERS[""]} - {""}
    if unknown := sorted(paper.keys() - known):
        raise SettingsError(f"unknown setting: {unknown[0]}")
    top = numbers(paper, NUMBERS[""], "")
    if top["go_on_degrees"] >= top["stop_degrees"]:
        raise SettingsError("go_on_degrees must be below stop_degrees")
    order = numbers(table_of(paper, "order"), NUMBERS["order"], "order.")
    sender = numbers(table_of(paper, "sender"), NUMBERS["sender"], "sender.")
    boxes = numbers(table_of(paper, "boxes"), NUMBERS["boxes"], "boxes.")
    limits = table_of(paper, mode)
    if unknown := sorted(limits.keys() - set(CHECKS)):
        raise SettingsError(f"unknown setting: {mode}.{unknown[0]}")
    return Settings(
        folder=Path(folder),
        mode=mode,
        look_seconds=top["look_seconds"],
        grace_seconds=top["grace_seconds"],
        fault_seconds=top["fault_minutes"] * 60,
        incomplete_seconds=top["incomplete_minutes"] * 60,
        keep_days=top["keep_days"],
        log_bytes=top["log_kilobytes"] * KILOBYTE,
        stop_degrees=top["stop_degrees"],
        go_on_degrees=top["go_on_degrees"],
        order_files=order["files"],
        order_bytes=order["gigabytes"] * GIGABYTE,
        sender_orders=sender["orders"],
        sender_files=sender["files"],
        sender_bytes=sender["gigabytes"] * GIGABYTE,
        sender_connections=sender["connections"],
        **boxes,
        **rest_of(table_of(paper, REST)),
        task_image=image_of(table_of(paper, TASK)),
        checks=numbers(limits, limits, f"{mode}."),
    )

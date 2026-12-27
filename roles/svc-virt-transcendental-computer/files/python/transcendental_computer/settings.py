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
}
CHECKS = (
    "memory_percent",
    "disk_gigabytes",
    "degrees",
    "card_percent",
    "card_megabytes",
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
        paper = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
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
    known = {"folder", "mode", "order", "sender", *MODES, *NUMBERS[""]}
    if unknown := sorted(paper.keys() - known):
        raise SettingsError(f"unknown setting: {unknown[0]}")
    top = numbers(paper, NUMBERS[""], "")
    if top["go_on_degrees"] >= top["stop_degrees"]:
        raise SettingsError("go_on_degrees must be below stop_degrees")
    order = numbers(table_of(paper, "order"), NUMBERS["order"], "order.")
    sender = numbers(table_of(paper, "sender"), NUMBERS["sender"], "sender.")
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
        checks=numbers(limits, limits, f"{mode}."),
    )

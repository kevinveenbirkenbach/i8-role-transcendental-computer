import json
from dataclasses import asdict, dataclass

from transcendental_computer.orders.safe import put_down

FILE = "wish.json"


@dataclass(frozen=True)
class Wish:
    pause: bool = False
    cancel: bool = False
    front: float = 0


def read(home):
    """
    Args:
        home: the folder of one order on this computer.

    Returns:
        What the owner wants of it; without a file nothing.
    """
    try:
        text = (home / FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return Wish()
    return Wish(**json.loads(text))


def write(home, wish):
    """
    Args:
        home: the folder of one order on this computer. The wish goes with it, so a later order of the same name never inherits it.
        wish: what the owner wants of the order from now on.
    """
    put_down(home / FILE, json.dumps(asdict(wish), indent=2) + "\n")

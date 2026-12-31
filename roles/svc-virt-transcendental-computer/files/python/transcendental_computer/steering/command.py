import dataclasses
import json
import os
import re
import time
import tomllib
from datetime import UTC, datetime

from transcendental_computer import settings_text
from transcendental_computer.machine.computer import available
from transcendental_computer.orders import wish
from transcendental_computer.orders.note import FILE as NOTE
from transcendental_computer.orders.note import OVER
from transcendental_computer.senders import NAME, is_order
from transcendental_computer.settings import FILE, SettingsError, load, parse
from transcendental_computer.steering import state
from transcendental_computer.steering.limits import Refused, limits

LOG, ACCOUNT = "steering.log", "SUDO_USER"
SIGNATURE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:+/=-]{0,127}")
MOST_AUTHOR = 80
WAYS = (
    "say state, limits, set NAME VALUE or order pause|go|cancel|move SENDER/ORDER; "
    "behind set and order may stand --by AUTHOR --signature NUMBER"
)
DONE = {
    "pause": "stands still until you let it go on",
    "go": "goes on",
    "cancel": "is cancelled",
    "move": "is the next one",
}


class Usage(Exception):
    pass


@dataclasses.dataclass(frozen=True)
class Author:
    name: str | None
    signature: str | None


def author_of(words):
    """
    Args:
        words: what was typed behind the command.

    Returns:
        The words without the author, and who makes the change, as far as the command was told.
    """
    match words:
        case [*rest, "--by", name, "--signature", signature]:
            if not name.strip() or not name.isprintable() or len(name) > MOST_AUTHOR:
                raise Refused(
                    f"the author must be a name of up to {MOST_AUTHOR} signs that can be printed"
                )
            if not SIGNATURE.fullmatch(signature):
                raise Refused(
                    "the number of the signature has letters, digits and . _ : + / = -, up to 128 of them"
                )
            return rest, Author(name, signature)
    return words, Author(None, None)


def record(settings, author, **change):
    """
    Args:
        settings: of this computer.
        author: of the change, with the number of the signature.
        change: what changes. It is on the disk before the change itself, so no change is ever without its line. The account that used sudo stands beside the author, because the author is only what the hub says.
    """
    line = {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "account": os.environ.get(ACCOUNT),
        "author": author.name,
        "signature": author.signature,
    } | change
    way = os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW | os.O_CLOEXEC
    number = os.open(settings.work / LOG, way, 0o600)
    with os.fdopen(number, "ab") as file:
        file.write((json.dumps(line) + "\n").encode())
        file.flush()
        os.fsync(number)


def value_of(values, name):
    table, _, key = name.rpartition(".")
    return (values.get(table, {}) if table else values).get(key)


def show_limits(home):
    """
    Args:
        home: the folder of the settings.

    Returns:
        For each setting that can be changed its value and its limits.
    """
    load(home)
    values = tomllib.loads(settings_text.read(home / FILE))
    found = limits(values, available())
    return {
        "limits": {
            name: limit.shown(name, value_of(values, name))
            for name, limit in found.items()
        }
    }


def change(home, name, word, author):
    """
    Args:
        home: the folder of the settings.
        name: of a setting, with its table and a dot in front when it stands in one.
        word: what it shall be.
        author: of the change.

    Returns:
        What it was and what it is. The program reads the file at its next look.
    """
    path = home / FILE
    with settings_text.held(home):
        text = settings_text.read(path)
        settings, values = parse(text, path), tomllib.loads(text)
        found = limits(values, available())
        if name not in found:
            raise Refused(f"{name[:80]!a} is no setting that can be changed from here")
        value, before = found[name].value(name, word), value_of(values, name)
        if value != before or type(value) is not type(before):
            new = settings_text.put(text, name, value)
            parse(new, path)
            record(settings, author, setting=name, before=before, after=value)
            settings_text.write(path, new)
    return {"setting": name, "sentence": f"{name} is {word} now"}


def order(home, what, place, author):
    """
    Args:
        home: the folder of the settings.
        what: pause, go, cancel or move.
        place: the sender, a slash and the name of the order.
        author: of the change.

    Returns:
        What happens to the order. The program sees it at its next look.
    """
    settings = load(home)
    sender, _, name = place.partition("/")
    missing = Refused(f"there is no order {place[:120]!a}")
    if not NAME.fullmatch(sender) or not is_order(name):
        raise missing
    folder = settings.work / sender / name
    try:
        note = json.loads((folder / NOTE).read_text(encoding="utf-8"))
        if note["state"] in OVER:
            raise Refused(f"{place} is over already")
        with settings_text.held(home):
            before = wish.read(folder)
            after = wanted(before, what)
            if after != before:
                record(settings, author, order=place, action=what)
                wish.write(folder, after)
    except FileNotFoundError:
        raise missing from None
    except (ValueError, TypeError, KeyError) as error:
        raise Refused(f"the note of {place} is damaged: {error!r}") from error
    return {"order": place, "sentence": f"{place} {DONE[what]}"}


def wanted(before, what):
    """
    Args:
        before: what the owner wanted of an order until now.
        what: pause, go, cancel or move.

    Returns:
        What the owner wants of it now.
    """
    match what:
        case "pause":
            return dataclasses.replace(before, pause=True)
        case "go":
            return dataclasses.replace(before, pause=False)
        case "cancel":
            return dataclasses.replace(before, cancel=True)
        case "move":
            return dataclasses.replace(before, front=time.time())
    raise Usage


def obey(home, words):
    """
    Args:
        home: the folder of the settings.
        words: what was typed behind the command.

    Returns:
        The answer.
    """
    match words:
        case ["state"]:
            return state.read(load(home))
        case ["limits"]:
            return show_limits(home)
    rest, author = author_of(words)
    match rest:
        case ["set", name, word]:
            return change(home, name, word, author)
        case ["order", what, place] if what in DONE:
            return order(home, what, place, author)
    raise Usage


def run(home, words):
    """
    Args:
        home: the folder of the settings.
        words: what was typed behind the command.

    Returns:
        The exit code. The answer is always one JSON object, also when something is refused.
    """
    try:
        answer, code = {"ok": True} | obey(home, words), 0
    except Usage:
        answer, code = {"ok": False, "sentence": WAYS}, 2
    except PermissionError as error:
        sentence = (
            f"{error.filename} is closed for you, put sudo in front of the command"
        )
        answer, code = {"ok": False, "sentence": sentence}, 1
    except (Refused, SettingsError, settings_text.NotChanged, OSError) as error:
        answer, code = {"ok": False, "sentence": str(error)}, 1
    print(json.dumps(answer, indent=2))
    return code

import re
import tomllib
from dataclasses import dataclass, replace
from fnmatch import fnmatchcase
from pathlib import Path

FILE, PROGRAM = "kind.toml", "run.sh"
NAME = re.compile(r"[a-z][a-z0-9-]{0,39}")
RESULT = re.compile(r"[a-z0-9][a-z0-9_-]{0,99}(\.[a-z0-9]{1,10}){1,2}")
RESERVED = ("status.json", "report.json", "log.txt")
LIMITS = (
    "memory_gigabytes",
    "processors",
    "processes",
    "scratch_gigabytes",
    "output_gigabytes",
    "output_files",
    "minutes",
    "run_minutes",
)
NEEDED = {"about", "card", "results", "limits", "fields"}
TOP = NEEDED | {"pieces", "asks_owner"}
SHAPES = {
    "file": {"endings"},
    "choice": {"choices"},
    "whole": {"least", "most"},
    "decimal": {"least", "most"},
    "words": {"most", "bytes"},
}
MORE = {"about", "type", "without", "above", "step"}
NUMERIC = {"whole": (int,), "decimal": (int, float)}


class KindError(Exception):
    pass


class Refused(Exception):
    pass


@dataclass(frozen=True)
class Kind:
    name: str
    about: str
    card: bool
    results: tuple
    limits: dict
    fields: dict
    pieces: dict | None
    program: str = ""
    owners_image: str = ""

    @property
    def asks_owner(self):
        """Returns: whether the owner names the image, and allows this kind to each sender one by one."""
        return bool(self.program)

    @property
    def image(self):
        own = f"transcendental-computer/{self.name}"
        return self.owners_image if self.asks_owner else own

    def told(self, words, paper):
        """
        Args:
            words: what a box of this program would be told.
            paper: the checked values of an order.

        Returns:
            What this box is told. In an image of the owner the command of the order stands word by word behind the program that starts it.
        """
        if not self.asks_owner:
            return words
        command = next(
            paper[name]
            for name, field in self.fields.items()
            if field["type"] == "words"
        )
        return ("-c", self.program, self.name, "/order", "/tmp", *command)

    def takes(self, name, piece):
        """
        Args:
            name: of a file the box hands over.
            piece: whether it belongs to a piece and not to the whole result.

        Returns:
            Whether the description allows it.
        """
        allowed = self.pieces["results"] if piece else self.results
        named = RESULT.fullmatch(name) and name not in RESERVED
        return bool(named) and any(fnmatchcase(name, pattern) for pattern in allowed)

    def check(self, paper, files):
        """
        Args:
            paper: what order.json holds, without the kind.
            files: the names of all files of the order.
        """
        if unknown := sorted(paper.keys() - self.fields.keys()):
            raise Refused(
                f"the kind {self.name} does not know the field {unknown[0]!a}"
            )
        for name, field in self.fields.items():
            if name in paper:
                check_value(name, field, paper[name], files)
            elif "without" not in field:
                raise Refused(f"the field {name} is missing")
        for name, field in self.fields.items():
            other = field.get("above")
            if name in paper and other in paper and paper[name] <= paper[other]:
                raise Refused(f"{name} must be above {other}")

    def spans(self, paper):
        """
        Args:
            paper: the checked values of an order.

        Returns:
            For each piece how many units lie before it and how many it has; nothing for a kind without pieces.
        """
        if not self.pieces:
            return []
        whole, size = paper[self.pieces["field"]], self.pieces["size"]
        return [(first, min(size, whole - first)) for first in range(0, whole, size)]

    def shown(self):
        """Returns: what a sender has to know about this kind."""
        return {
            "about": self.about,
            "can_use_a_graphics_card": self.card,
            "results": list(self.results),
            "minutes_at_most": self.limits["minutes"],
            "fields": self.fields,
        }


def file_fault(field, value, files):
    ends = tuple(field["endings"])
    good = type(value) is str and value in files and value.lower().endswith(ends)
    return (
        ""
        if good
        else f"must name a file of the order that ends with {' or '.join(ends)}"
    )


def choice_fault(field, value, _files):
    choices = field["choices"]
    good = any(type(value) is type(each) and value == each for each in choices)
    return "" if good else f"must be one of {', '.join(map(str, choices))}"


def number_fault(field, value, _files):
    shape, least, most = field["type"], field["least"], field["most"]
    if type(value) not in NUMERIC[shape] or not least <= value <= most:
        return f"must be a {shape} number from {least} to {most}"
    if "step" in field and value % field["step"]:
        return f"must be a multiple of {field['step']}"
    return ""


def words_fault(field, value, _files):
    """
    Args:
        field: its description.
        value: what the order says.

    Returns:
        What is wrong with it, or nothing. No word is cut, joined or changed.
    """
    most, room = field["most"], field["bytes"]
    fault = f"must be a list of 1 to {most} words with up to {room} bytes, the first one not empty"
    if not isinstance(value, list) or not 0 < len(value) <= most or not value[0]:
        return fault
    if not all(type(each) is str and "\0" not in each for each in value):
        return fault
    try:
        size = sum(len(each.encode()) for each in value)
    except UnicodeEncodeError:
        return fault
    return fault if size > room else ""


FAULTS = {
    "file": file_fault,
    "choice": choice_fault,
    "words": words_fault,
} | dict.fromkeys(NUMERIC, number_fault)


def check_value(name, field, value, files):
    """
    Args:
        name: of the field.
        field: its description.
        value: what the order says.
        files: the names of all files of the order.
    """
    if fault := FAULTS[field["type"]](field, value, files):
        raise Refused(f"{name} {fault}")


def demand(right, where, sentence):
    if not right:
        raise KindError(f"{where}: {sentence}")


def texts(value):
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(each, str) and each for each in value)
    )


def file_shape(field):
    return "" if texts(field["endings"]) else "endings must be a list of words"


def choice_shape(field):
    sound = isinstance(field["choices"], list) and field["choices"]
    return "" if sound else "choices must be a list"


def words_shape(field):
    counts = (field["most"], field["bytes"])
    sound = all(type(each) is int and each > 0 for each in counts)
    return "" if sound else "most and bytes must be whole numbers above 0"


def number_shape(field):
    ends, kinds = (field["least"], field["most"]), NUMERIC[field["type"]]
    sound = all(type(each) in kinds for each in ends) and ends[0] <= ends[1]
    return "" if sound else "least and most must be numbers, the smaller one first"


WRONG_SHAPES = {
    "file": file_shape,
    "choice": choice_shape,
    "words": words_shape,
} | dict.fromkeys(NUMERIC, number_shape)


def field_of(where, name, field, names):
    """
    Args:
        where: the description, for the sentence of a fault.
        name: of the field.
        field: its table.
        names: of all fields.
    """
    demand(
        isinstance(field, dict) and field.get("type") in SHAPES,
        where,
        f"{name} needs a type: {', '.join(SHAPES)}",
    )
    needed = SHAPES[field["type"]]
    demand(
        needed <= field.keys() <= needed | MORE,
        where,
        f"{name} must hold {', '.join(sorted(needed))}",
    )
    demand(
        isinstance(field.get("about"), str), where, f"{name} needs a sentence about it"
    )
    demand(
        name != "kind" and ("above" not in field or field["above"] in names),
        where,
        f"{name} names a field that is not there",
    )
    fault = WRONG_SHAPES[field["type"]](field)
    demand(not fault, where, f"{name}: {fault}")


def limits_of(where, limits):
    """
    Args:
        where: the description, for the sentence of a fault.
        limits: its table of limits.
    """
    sound = isinstance(limits, dict) and limits.keys() == set(LIMITS)
    sound = sound and all(type(each) is int and each > 0 for each in limits.values())
    demand(sound, where, f"limits needs whole numbers for {', '.join(LIMITS)}")


def pieces_of(where, pieces, fields):
    """
    Args:
        where: the description, for the sentence of a fault.
        pieces: its table of pieces.
        fields: all fields.
    """
    sound = isinstance(pieces, dict) and pieces.keys() == {"field", "size", "results"}
    demand(sound, where, "pieces needs field, size and results")
    counted = fields.get(pieces["field"], {})
    sound = counted.get("type") == "whole" and "without" not in counted
    demand(sound, where, "pieces.field must name a whole number that is never missing")
    sound = type(pieces["size"]) is int and pieces["size"] > 0
    demand(sound, where, "pieces.size must be a whole number above 0")
    demand(
        texts(pieces["results"]), where, "pieces.results must be a list of file names"
    )


def program_of(where, paper):
    """
    Args:
        where: the description of a kind that asks the owner.
        paper: what it holds.

    Returns:
        The program that starts the command of an order in the image of the owner.
    """
    commands = [each for each in paper["fields"].values() if each["type"] == "words"]
    sound = len(commands) == 1 and "without" not in commands[0]
    demand(sound, where, "asks_owner needs exactly one field with words")
    sound = not paper["card"] and "pieces" not in paper
    demand(sound, where, "asks_owner goes without a graphics card and without pieces")
    try:
        program = where.with_name(PROGRAM).read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        raise KindError(f"{where}: {PROGRAM} cannot be read: {error}") from error
    demand(program, where, f"{PROGRAM} is empty")
    return program


def read(folder):
    """
    Args:
        folder: of one kind of work, named like the kind.

    Returns:
        The kind, its description checked.
    """
    where = folder / FILE
    try:
        paper = tomllib.loads(where.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise KindError(f"{where} cannot be read: {error}") from error
    demand(
        NAME.fullmatch(folder.name),
        where,
        "the folder needs a name of small letters, digits and -",
    )
    demand(
        NEEDED <= paper.keys() <= TOP,
        where,
        f"it must hold {', '.join(sorted(NEEDED))}",
    )
    asks = paper.get("asks_owner", False)
    sound = isinstance(paper["about"], str) and type(paper["card"]) is bool
    demand(
        sound and type(asks) is bool,
        where,
        "about is a sentence, card and asks_owner yes or no",
    )
    demand(texts(paper["results"]), where, "results must be a list of file names")
    limits_of(where, paper["limits"])
    fields, pieces = paper["fields"], paper.get("pieces")
    demand(isinstance(fields, dict), where, "fields must be a table")
    for name, field in fields.items():
        field_of(where, name, field, fields)
    if pieces is not None:
        pieces_of(where, pieces, fields)
    return Kind(
        folder.name,
        paper["about"],
        paper["card"],
        tuple(paper["results"]),
        paper["limits"],
        fields,
        pieces,
        program_of(where, paper) if asks else "",
    )


def read_all(folder):
    """
    Args:
        folder: holds one folder for each kind.

    Returns:
        All kinds by name.
    """
    return {
        each.name: read(each)
        for each in sorted(Path(folder).iterdir())
        if (each / FILE).is_file()
    }


def orderable(kinds, image, allowed):
    """
    Args:
        kinds: all kinds of work, by name.
        image: that the owner named for commands of a sender, or nothing.
        allowed: the names of the kinds the owner allowed this sender one by one.

    Returns:
        What this sender may order. A kind that asks the owner is among it only with an image and with the permission.
    """
    return {
        name: replace(kind, owners_image=image) if kind.asks_owner else kind
        for name, kind in kinds.items()
        if not kind.asks_owner or image and name in allowed
    }


def offer(kinds, settings):
    """
    Args:
        kinds: that this sender may order, by name.
        settings: hold the limits of a sender.

    Returns:
        What a sender may order, from the same descriptions every order is checked with.
    """
    return {
        "kinds": {name: kind.shown() for name, kind in kinds.items()},
        "limits": {
            "files_of_an_order": settings.order_files,
            "gigabytes_of_an_order": settings.order_bytes / 10**9,
            "orders": settings.sender_orders,
            "gigabytes_of_all_orders": settings.sender_bytes / 10**9,
            "days_until_orders_and_results_are_deleted": settings.keep_days,
        },
    }

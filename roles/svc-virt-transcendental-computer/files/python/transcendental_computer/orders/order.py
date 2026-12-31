import contextlib
import errno
import hashlib
import json
import os
import re
import stat

from transcendental_computer.orders.kind import Refused
from transcendental_computer.orders.safe import blocks, plain

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
SUM = re.compile(r"([0-9a-f]{64}) [ *](?:\./)?(.+)")
PAPER, SUMS, READY, CANCEL = "order.json", "SHA256SUMS", "READY", "CANCEL"
MOST_TEXT, MOST_PATH = 1_000_000, 200
MOVED = (
    errno.ENOENT,
    errno.ENOTDIR,
    errno.EISDIR,
    errno.ELOOP,
    errno.EINVAL,
    errno.EFBIG,
    errno.ENXIO,
)


class Incomplete(Exception):
    pass


class Cancelled(Exception):
    pass


def seen(folder, name, path, most):
    """
    Args:
        folder: an order or a folder below it, open.
        name: of something in it.
        path: the same, seen from the order.
        most: how many files and folders and how many bytes the order may hold.

    Returns:
        For each file its size and when it was changed, and how many folders there are.
    """
    state = folder.state(name)
    if state is None:
        raise Incomplete(f"{path!a} went away")
    if not path.isprintable() or len(path) > MOST_PATH:
        raise Refused(
            f"the file name {path[:MOST_PATH]!a} is too long or has signs that cannot be printed"
        )
    if stat.S_ISDIR(state.st_mode):
        with folder.below(name) as inner:
            found, folders = listing(inner, most, path + "/")
        return found, folders + 1
    if not plain(state):
        raise Refused(f"{path!a} is not a plain file")
    return {path: (state.st_size, state.st_mtime_ns)}, 0


def listing(folder, most, before):
    """
    Args:
        folder: an order as it lies there now, or a folder below it, open.
        most: how many files and folders and how many bytes it may hold.
        before: the names of the folders above, with a slash at the end.

    Returns:
        For each file its size and when it was changed, and how many folders there are.
    """
    found, folders, size = {}, 0, 0
    for name in folder.names():
        more, inner = seen(folder, name, before + name, most)
        found |= more
        folders += inner
        size += sum(each for each, _ in more.values())
        if len(found) + folders > most[0] or size > most[1]:
            raise Refused(
                f"the order has more than {most[0]} files or {most[1] // 10**9} GB"
            )
    return found, folders


def sums_of(data):
    """
    Args:
        data: what SHA256SUMS holds.

    Returns:
        The sum of each file it names.
    """
    lines = data.decode("utf-8", "replace").splitlines()
    named = {match[2]: match[1] for match in map(SUM.fullmatch, lines) if match}
    if len(named) != len(lines):
        raise Incomplete(f"{SUMS} has a line that is no sum")
    return {name: each for name, each in named.items() if name != READY}


def mark_of(folder, found):
    """
    Args:
        folder: an order, open.
        found: its files, as listed.

    Returns:
        A sum that changes when the order changes, but not when the same files are brought again.
    """
    own = {SUMS, READY, CANCEL}
    files = [[name, *state] for name, state in found.items() if name not in own]
    sums = ""
    if SUMS in found:
        with still_there(SUMS):
            sums = hashlib.sha256(folder.read(SUMS, MOST_TEXT)).hexdigest()
    paper = json.dumps([sorted(files), sorted(own & found.keys()), sums])
    return hashlib.sha256(paper.encode()).hexdigest()


def copy(source, path, size, target, pulse):
    """
    Args:
        source: the folder of the order.
        path: of a file below it.
        size: that it had when the order was measured; it may not grow any more.
        target: gets the content.
        pulse: called between two blocks, says whether the order was cancelled.

    Returns:
        The sum of what was copied.
    """
    first, _, rest = path.partition("/")
    if rest:
        with source.below(first) as inner:
            return copy(inner, rest, size, target, pulse)
    whole = hashlib.sha256()
    with source.reader(first) as file, target.open("xb") as place:
        for block in blocks(file):
            if pulse():
                raise Cancelled
            size -= len(block)
            if size < 0:
                raise Incomplete(f"{path!a} still grows")
            whole.update(block)
            place.write(block)
    return whole.hexdigest()


@contextlib.contextmanager
def still_there(name):
    """
    Args:
        name: of a file somebody else may move or swap while it is read.
    """
    try:
        yield
    except OSError as error:
        if error.errno in MOVED:
            raise Incomplete(f"{name!a} changed while it was read") from error
        raise


def take(source, found, target, pulse):
    """
    Args:
        source: the folder of the order, which may change at any time.
        found: its files, from listing.
        target: gets a copy that nobody changes; it is there and empty.
        pulse: called between two blocks, says whether the order was cancelled.
    """
    if not source.has(READY):
        raise Incomplete(f"{READY} is missing")
    if SUMS not in found:
        raise Incomplete(f"{SUMS} is missing")
    with still_there(SUMS):
        data = source.read(SUMS, MOST_TEXT)
    wanted = sums_of(data)
    (target / SUMS).write_bytes(data)
    names = set(found) - {SUMS, READY, CANCEL}
    if names != wanted.keys():
        odd = min(names ^ wanted.keys())
        raise Incomplete(f"{SUMS} and the files do not fit together, first {odd!a}")
    if PAPER not in names:
        raise Refused(f"{PAPER} is missing")
    for name in sorted(names):
        place = target / name
        place.parent.mkdir(parents=True, exist_ok=True)
        with still_there(name):
            there = copy(source, name, found[name][0], place, pulse)
        if there != wanted[name]:
            raise Incomplete(f"the sum of {name!a} is wrong")


def kind_in(order, kinds):
    """
    Args:
        order: the folder of an order as it lies there now, open.
        kinds: all kinds of work, by name.

    Returns:
        The kind it names, only to show it. Nothing when that cannot be said yet.
    """
    try:
        paper = json.loads(order.read(PAPER, MOST_TEXT))
    except (OSError, ValueError, RecursionError):
        return ""
    name = paper.get("kind") if isinstance(paper, dict) else None
    return name if isinstance(name, str) and name in kinds else ""


def paper_of(folder, kinds):
    """
    Args:
        folder: the copy of an order.
        kinds: all kinds of work, by name.

    Returns:
        Its kind and its values, every one checked.
    """
    path = folder / PAPER
    if path.stat().st_size > MOST_TEXT:
        raise Refused(f"{PAPER} is too large")
    try:
        paper = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, RecursionError) as error:
        raise Refused(f"{PAPER} is not readable as JSON") from error
    if not isinstance(paper, dict):
        raise Refused(f"{PAPER} must hold names and values")
    name = paper.pop("kind", None)
    kind = kinds.get(name) if isinstance(name, str) else None
    if kind is None:
        raise Refused(f"kind must be one of {', '.join(sorted(kinds))}")
    files = {
        (os.path.relpath(os.path.join(home, each), folder))
        for home, _, names in os.walk(folder)
        for each in names
    }
    kind.check(paper, files)
    return kind, paper

import contextlib
import copy
import fcntl
import json
import os
import re
import tomllib

from transcendental_computer.orders.safe import WRITE, sync

TABLE = re.compile(r"\s*\[([^\[\]]+)\]\s*(?:#.*)?")
LINE = r"""(\s*{key}\s*=\s*)("[^"\\]*"|'[^']*'|[^\s#"'\[{{]+)(\s*(?:#.*)?)"""
TOP, FIRST = "", "boxes"
NEW_CHECKS = ("free_cores", "swap_percent", "card_percent_beside")
LOCK = ".lock"


class NotChanged(Exception):
    pass


def tables(lines):
    """
    Args:
        lines: of the settings file.

    Returns:
        For each line the name of the table it stands in; those above the first table stand in none.
    """
    table, found = TOP, []
    for line in lines:
        head = TABLE.fullmatch(line)
        table = head[1].strip() if head else table
        found.append(table)
    return found


def put(text, name, value):
    """
    Args:
        text: of the settings file.
        name: of a setting, with its table and a dot in front when it stands in one.
        value: a whole number, a word, or yes or no as true or false.

    Returns:
        The text with this setting changed or added. Every other line, comments included, is as before.
    """
    table, _, key = name.rpartition(".")
    lines, new = text.split("\n"), json.dumps(value)
    where = tables(lines)
    way = re.compile(LINE.format(key=re.escape(key)))
    for number, line in enumerate(lines):
        found = way.fullmatch(line) if where[number] == table else None
        if found:
            lines[number] = found[1] + new + found[3]
            break
    else:
        add(lines, where, table, f"{key} = {new}")
    changed = "\n".join(lines)
    wanted = copy.deepcopy(tomllib.loads(text))
    place = wanted.setdefault(table, {}) if table else wanted
    if isinstance(place, dict):
        place[key] = value
    if not isinstance(place, dict) or not same(changed, wanted):
        raise NotChanged(
            f"the settings file is written in a way in which {name} cannot be changed from here, change it there by hand"
        )
    return changed


def same(text, wanted):
    """
    Args:
        text: of a settings file.
        wanted: the values it must hold.

    Returns:
        Whether it holds exactly these.
    """
    try:
        return tomllib.loads(text) == wanted
    except ValueError:
        return False


def add(lines, where, table, line):
    """
    Args:
        lines: of the settings file; gets one more.
        where: for each line the name of its table.
        table: gets the line at its end; a missing one is made at the end of the file.
        line: a setting.
    """
    if table and table not in where:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", f"[{table}]", line, ""]
        return
    own = [number for number, each in enumerate(where) if each == table]
    used = [number for number in own if lines[number].partition("#")[0].strip()]
    lines.insert(max(used) + 1 if used else 0, line)


def complete(text, shipped):
    """
    Args:
        text: of the settings file, perhaps from an older version of this program.
        shipped: the text of the one that comes with this version.

    Returns:
        The text with every table it did not know yet, and the names of all lines that came with them.
    """
    old, new, names = tomllib.loads(text), tomllib.loads(shipped), []
    for table, values in new.items():
        if not isinstance(values, dict):
            continue
        there = old.get(table)
        for key in values:
            fresh = FIRST not in old and key in NEW_CHECKS and key not in (there or {})
            if there is None or fresh:
                text = put(text, f"{table}.{key}", values[key])
                names.append(f"{table}.{key}")
    return text, names


@contextlib.contextmanager
def held(home):
    """
    Args:
        home: the folder of the settings. Only one program at a time changes something in it; another one waits here. The lock is closed for other accounts, so none of them can keep it.
    """
    way = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
    number = os.open(home / LOCK, way, 0o600)
    try:
        fcntl.flock(number, fcntl.LOCK_EX)
        yield
    finally:
        os.close(number)


def read(path):
    """
    Args:
        path: of the settings file.

    Returns:
        Its text, with the ends of its lines as they are.
    """
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        raise NotChanged(f"{path} is no text in UTF-8: {error}") from error


def write(path, text):
    """
    Args:
        path: of the settings file, which is there. At every moment it holds either the old or the new text as a whole; its owner and its rights stay.
        text: the new one.
    """
    place = path.resolve()
    state = place.stat()
    draft = place.with_name(f".{place.name}.draft")
    draft.unlink(missing_ok=True)
    number = os.open(draft, WRITE, 0o600)
    with os.fdopen(number, "wb") as file:
        if os.geteuid() == 0:
            os.fchown(number, state.st_uid, state.st_gid)
        os.fchmod(number, state.st_mode & 0o777)
        file.write(text.encode("utf-8"))
        file.flush()
        os.fsync(number)
    draft.replace(place)
    sync(place.parent)

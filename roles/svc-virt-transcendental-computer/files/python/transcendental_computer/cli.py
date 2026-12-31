import fcntl
import os
import shutil
import signal
import socket
import sys
import time
from pathlib import Path

from transcendental_computer import door, first, installer
from transcendental_computer.machine.box import ComputerFault, clear
from transcendental_computer.machine.computer import Computer
from transcendental_computer.orders.answers import say
from transcendental_computer.orders.kind import KindError, read_all
from transcendental_computer.orders.line import line
from transcendental_computer.orders.note import RUNNING, Book
from transcendental_computer.senders import (
    ORDERS,
    SenderError,
    Senders,
    unfinished,
)
from transcendental_computer.settings import TASK, SettingsError, load
from transcendental_computer.station import Station
from transcendental_computer.steering.command import run as steer

USAGE = """transcendental-computer COMMAND
  status              the line, the running order and the last results
  add NAME KEY        a sender who brings orders by SSH; KEY is the public key in quotes
  add NAME FOLDER     a sender whose folder a cloud program keeps in step
  remove NAME         takes a sender away; orders and results stay
  allow NAME KIND     lets a sender order a kind that needs your permission, for example task
  forbid NAME KIND    takes this permission away
  renew               makes the images anew, with the newest browser and video program
  try KIND            puts the example of a kind of work in line and waits for its result
  steer ...           for the hub: shows the state and changes settings, answers in JSON
  uninstall           removes everything except orders and results"""
KINDS = Path(__file__).parent.parent.parent / "kinds"
LAST = 10


class Usage(Exception):
    pass


def stop(*_):
    raise SystemExit(0)


def serve(home, settings, senders):
    signal.signal(signal.SIGTERM, stop)
    os.umask(0o022)
    settings.claim()
    settings.work.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (settings.work / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            say("this program is running already")
            return 1
        clear()
        book = Book(settings.work, resume=True)
        machine = Computer(settings, home)
        station = Station(machine, senders.all, read_all(KINDS), book)
        said = ""
        while True:
            try:
                worked, trouble = station.turn(), ""
            except (OSError, ValueError, ComputerFault) as error:
                worked, trouble = False, f"this computer has a fault: {error}"
            reason = trouble or (
                f"the work waits: {station.busy}" if station.busy else ""
            )
            if reason and reason != said:
                say(reason)
            said = reason
            if not worked:
                time.sleep(station.settings.look_seconds)


def status(home, settings, senders):
    """
    Args:
        home: the folder of the settings.
        settings: of this computer.
        senders: all senders of this computer.

    Returns:
        The exit code.
    """
    book, busy = Book(settings.work, resume=False), Computer(settings, home).wait()
    notes = sorted(book.notes.values(), key=lambda each: each.finished)
    running = [note for note in notes if note.state == RUNNING]
    everybody = senders.all()
    names = [
        " ".join((each.name, *map("+{}".format, each.kinds))) for each in everybody
    ]
    print(
        f"Senders: {', '.join(names) if names else 'none yet, add one with: transcendental-computer add'}"
    )
    print(f"Mode: {settings.mode}{f', no new work now: {busy}' if busy else ''}")
    show_line(book, running)
    show_results([note for note in notes if note.over][-LAST:])
    show_unfinished(everybody)
    return 0


def show_results(notes):
    print("Last results:")
    for note in notes:
        reason = f", {note.sentence}" if note.sentence else ""
        print(
            f"  {time.ctime(note.finished)}  {note.sender}/{note.order}: {note.state}{reason}"
        )


def show_unfinished(senders):
    for sender in senders:
        for name in unfinished(sender.folder / ORDERS):
            print(f"Not complete, READY is missing: {sender.folder / ORDERS / name}")


def show_line(book, running):
    """
    Args:
        book: the notes about all orders.
        running: the notes of all orders that are worked on now.
    """
    for note in running:
        print(f"Running: {note.sender}/{note.order} since {time.ctime(note.started)}")
    if not running:
        print("Running: nothing")
    print("In line:")
    keys = {(note.sender, note.order) for note in running}
    for place, key in enumerate(line(book, keys), start=1):
        reason = f" - {book.notes[key].reason}" if book.notes[key].reason else ""
        print(f"  {place}. {'/'.join(key)}{reason}")


def add(senders, name, way):
    """
    Args:
        senders: all senders of this computer.
        name: of the new one.
        way: the public SSH key or a whole path.

    Returns:
        The exit code.
    """
    folder = way if way.startswith("/") else ""
    if not folder and not shutil.which("sshd", path="/usr/sbin:/usr/bin:/sbin:/bin"):
        raise SenderError(
            f"the SSH server is missing. {installer.how('openssh', installer.RELEASE)}"
        )
    before = senders.known(name)
    sender = senders.add(name, "" if folder else way, folder)
    if before == senders.known(name):
        print(f"OK: nothing changed, {name} is there already")
        return 0
    if folder:
        print(
            f"OK: {name} brings orders into {sender.folder}/orders and finds the answers in {sender.folder}/results"
        )
        print("Share exactly this folder with the small computer in your cloud.")
        return 0
    print(f"OK: {name} can bring orders to {sender.account}@{socket.gethostname()}")
    print("On the small computer:")
    print("  1. Copy the file order.sh from this repository to it.")
    print(
        f"  2. Put an order in and wait up to 60 minutes: ./order.sh {sender.account}@{socket.gethostname()} FOLDER 60"
    )
    print("If it does not know the name of this computer, use its address instead.")
    return 0


def permit(settings, senders, name, kind, allowed):
    """
    Args:
        settings: of this computer.
        senders: all senders of this computer.
        name: of one of them.
        kind: that needs a permission.
        allowed: whether the sender may order it from now on.

    Returns:
        The exit code.
    """
    asking = [each.name for each in read_all(KINDS).values() if each.asks_owner]
    if kind not in asking:
        raise SenderError(f"only these kinds need a permission: {', '.join(asking)}")
    senders.permit(name, kind, allowed)
    print(f"OK: {name} {'may' if allowed else 'may not'} order {kind}")
    if allowed and not settings.task_image:
        print(
            f"NOTE: nobody can order it before you name an image under [{TASK}] in the settings."
        )
    return 0


def run(home, words):
    """
    Args:
        home: the folder of the settings.
        words: the command and what belongs to it.

    Returns:
        The exit code.
    """
    match words:
        case ["install", source]:
            return installer.install(home, Path(source))
        case ["renew"]:
            return installer.renew()
        case ["clear"]:
            clear()
            return 0
        case ["steer", *more]:
            return steer(home, more)
    settings = load(home)
    return manage(home, settings, Senders(home, settings), words)


def manage(home, settings, senders, words):
    """
    Args:
        home: the folder of the settings.
        settings: of this computer.
        senders: all senders of this computer.
        words: the command and what belongs to it.

    Returns:
        The exit code.
    """
    match words:
        case ["serve"]:
            return serve(home, settings, senders)
        case ["status"]:
            return status(home, settings, senders)
        case ["add", name, way]:
            settings.claim()
            return add(senders, name, way)
        case ["remove", name]:
            sender = senders.remove(name)
            print(f"OK: {name} is gone. The orders and results stay in {sender.folder}")
            return 0
        case ["allow" | "forbid" as word, name, kind]:
            return permit(settings, senders, name, kind, word == "allow")
        case ["try", kind]:
            settings.claim()
            return first.run(settings, senders, KINDS, kind)
        case ["door", name]:
            sender = senders.one(name)
            return door.enter(sender, senders.places(name), settings) if sender else 1
        case ["uninstall"]:
            return installer.uninstall(home, settings, senders)
    raise Usage


def main(words):
    """
    Args:
        words: the folder of the settings, the command and what belongs to it.

    Returns:
        The exit code.
    """
    home, *rest = words
    try:
        return run(Path(home), rest)
    except Usage:
        print(USAGE, file=sys.stderr)
        return 2
    except (
        SettingsError,
        KindError,
        SenderError,
        ComputerFault,
        installer.Missing,
    ) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    except PermissionError as error:
        print(f"FAIL: {error}. Put sudo in front of the command.", file=sys.stderr)
        return 1

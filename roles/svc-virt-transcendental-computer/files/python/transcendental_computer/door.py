import fcntl
import os
import resource
import shutil
import signal
import subprocess
import sys

from transcendental_computer.senders import ORDERS, unfinished, use

PROGRAM, NICE = "rrsync", 10
MOST_NAMES = 10


def limit(most):
    resource.setrlimit(resource.RLIMIT_FSIZE, (most, most))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def place_of(places, many):
    """
    Args:
        places: a folder that only the account of the sender can open.
        many: how many connections the sender may have at once.

    Returns:
        A place that is taken until this program ends, or nothing when all are taken.
    """
    for number in range(many):
        place = (places / str(number)).open("wb")
        try:
            fcntl.flock(place, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            place.close()
        else:
            return place
    return None


def enter(sender, places, settings):
    """
    Args:
        sender: whose key was used. With full orders the sender can still fetch, but change nothing.
        places: the folder that counts the connections of the sender.
        settings: hold the limits of a sender.

    Returns:
        The exit code.
    """
    program = shutil.which(PROGRAM)
    if not program:
        print(
            f"{PROGRAM} is missing on the big computer; install the package rsync there",
            file=sys.stderr,
        )
        return 1
    place = place_of(places, settings.sender_connections)
    if not place:
        print("too many connections at once, try again", file=sys.stderr)
        return 1
    with place:
        return carry(program, sender, settings)


def carry(program, sender, settings):
    """
    Args:
        program: that takes and gives the files.
        sender: whose key was used.
        settings: hold the limits of a sender.

    Returns:
        The exit code.
    """
    orders, most = sender.folder / ORDERS, settings.sender_files
    full = is_full(use(orders, most), settings)
    if full:
        print(why_full(orders, settings), file=sys.stderr)
    limit(settings.order_bytes)
    os.umask(0o077)
    os.nice(NICE)
    words = [
        program,
        "-munge",
        "-no-lock",
        *(["-ro"] if full else []),
        str(sender.folder),
    ]
    with subprocess.Popen(words, start_new_session=True) as work:
        while True:
            try:
                return work.wait(timeout=settings.look_seconds)
            except subprocess.TimeoutExpired:
                if not full and is_full(use(orders, most), settings):
                    os.killpg(work.pid, signal.SIGKILL)
                    print(why_full(orders, settings), file=sys.stderr)
                    return 1


def is_full(used, settings):
    size, count = used
    return size >= settings.sender_bytes or count >= settings.sender_files


def why_full(orders, settings):
    """
    Args:
        orders: the folder with the orders of the sender.
        settings: hold the limits of a sender.

    Returns:
        Why the sender can only fetch, and what ends that.
    """
    limits = f"{settings.sender_bytes // 10**9} GB or {settings.sender_files} files"
    sentence = f"your orders hold more than {limits}, so you can only fetch until old ones are deleted"
    left = unfinished(orders)
    if not left:
        return sentence
    return f"{sentence}. These are not complete and stay until the owner of the big computer deletes them: {', '.join(left[:MOST_NAMES])}"

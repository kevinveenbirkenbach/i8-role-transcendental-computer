import hashlib
import json
import shutil
import time

from transcendental_computer.orders.kind import orderable, read
from transcendental_computer.orders.order import NAME, READY, SUMS
from transcendental_computer.orders.result import DONE, FAILED, STATUS
from transcendental_computer.senders import ORDERS, RESULTS, SenderError
from transcendental_computer.settings import TASK

SENDER = "first"
EXAMPLE = "example"


def seal(folder):
    """
    Args:
        folder: an order; gets the sums of all its files and is ready then.
    """
    files = sorted(
        each
        for each in folder.rglob("*")
        if each.is_file() and each.name not in {SUMS, READY}
    )
    lines = [
        f"{hashlib.sha256(each.read_bytes()).hexdigest()}  {each.relative_to(folder)}\n"
        for each in files
    ]
    (folder / SUMS).write_text("".join(lines), encoding="utf-8")
    (folder / READY).touch()


def run(settings, senders, kinds, kind):
    """
    Args:
        settings: of this computer.
        senders: all senders of this computer.
        kinds: the folder with all kinds of work.
        kind: whose example is ordered.

    Returns:
        The exit code.
    """
    example = kinds / kind / EXAMPLE
    if not NAME.fullmatch(kind) or not example.is_dir():
        raise SenderError(
            f"there is no example for {kind}, only for {', '.join(sorted(each.name for each in kinds.iterdir()))}"
        )
    folder = settings.senders / SENDER
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    sender = senders.add(SENDER, "", str(folder))
    if not orderable({kind: read(kinds / kind)}, settings.task_image, sender.kinds):
        raise SenderError(
            f"{kind} needs an image, named under [{TASK}] in the settings, and your permission: transcendental-computer allow {SENDER} {kind}"
        )
    name = f"{time.strftime('%Y-%m-%d_%H%M%S')}-{kind}"
    order, answer = sender.folder / ORDERS / name, sender.folder / RESULTS / name
    shutil.copytree(example, order)
    seal(order)
    print(f"The order {name} is in line. Ctrl+C ends only the waiting.", flush=True)
    said = ""
    while not (answer / DONE).exists() and not (answer / FAILED).exists():
        if (answer / STATUS).exists():
            paper = json.loads((answer / STATUS).read_text(encoding="utf-8"))
            line = f"{paper['state']} {paper['sentence']}".strip()
            if line != said:
                print(line, flush=True)
            said = line
        time.sleep(1)
    if (answer / FAILED).exists():
        print(
            f"FAIL: {(answer / FAILED).read_text(encoding='utf-8').strip()}. The log lies in {answer}"
        )
        return 1
    print(f"OK: the result lies in {answer}")
    return 0

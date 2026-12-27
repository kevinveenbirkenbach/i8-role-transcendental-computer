import hashlib

from transcendental_computer.orders import note as state
from transcendental_computer.orders.order import SUMS, Cancelled
from transcendental_computer.orders.safe import blocks

DONE, FAILED, STATUS, REPORT = "DONE", "FAILED", "status.json", "report.json"


def hashed(thing):
    """
    Args:
        thing: a file or some bytes.

    Returns:
        The sum of it.
    """
    if isinstance(thing, bytes):
        return hashlib.sha256(thing).hexdigest()
    with thing.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def ended(name, results):
    """
    Args:
        name: of an order.
        results: the folder with all results of the sender, open.

    Returns:
        How the order ended before, as its result says, or nothing.
    """
    if not results.is_folder(name):
        return ""
    with results.below(name) as result:
        endings = {DONE: state.DONE, FAILED: state.FAILED}
        return next((endings[each] for each in endings if result.has(each)), "")


class Result:
    def __init__(self, folder):
        """
        Args:
            folder: of the result, open. Nothing in it is trusted, every file is written new.
        """
        self.folder, self.sums = folder, {}

    def write(self, name, parts):
        whole = hashlib.sha256()

        def counted():
            for part in parts:
                whole.update(part)
                yield part

        self.folder.write(name, counted())
        self.sums[name] = whole.hexdigest()

    def add(self, name, path, pulse):
        """
        Args:
            name: of the file in the result.
            path: of the file on this computer.
            pulse: called between two blocks, says whether the order was cancelled.
        """

        def parts():
            with path.open("rb") as file:
                for block in blocks(file):
                    if pulse():
                        raise Cancelled
                    yield block

        self.write(name, parts())

    def close(self, status, sentence, good):
        """
        Args:
            status: the last one of this order.
            sentence: why it failed, or nothing.
            good: whether it ends with DONE.
        """
        sums = "".join(f"{each}  {name}\n" for name, each in sorted(self.sums.items()))
        self.folder.write(SUMS, [sums.encode()])
        self.folder.write(STATUS, status)
        self.folder.write(
            DONE if good else FAILED, [f"{sentence}\n".encode() if sentence else b""]
        )

import shutil
import time

from transcendental_computer.machine.box import (
    Box,
    ComputerFault,
    Interrupted,
    Log,
    OrderFailed,
    Parcel,
    Task,
)
from transcendental_computer.orders.answers import say
from transcendental_computer.orders.order import (
    SUMS,
    Incomplete,
    listing,
    mark_of,
    paper_of,
    take,
)
from transcendental_computer.orders.result import hashed
from transcendental_computer.orders.safe import Folder, settle
from transcendental_computer.senders import ORDERS


class Busy(Exception):
    pass


class MakeRoom(Exception):
    pass


class Maker:
    def __init__(self, computer, kinds, book, station):
        """
        Args:
            computer: says when no work begins, whether it has a graphics card and whether it is too hot.
            kinds: all kinds of work, by name.
            book: the notes about all orders.
            station: says whether the order was cancelled and whether an order of another sender could begin.
        """
        self.computer, self.settings = computer, computer.settings
        self.kinds, self.book, self.station = kinds, book, station
        self.before, self.share, self.parcel = 0, 0, None

    def percent(self):
        """Returns: how much of the running order is done."""
        now = self.parcel.percent / 100 if self.parcel else 0
        return int(100 * (self.before + self.share * now))

    def fetch(self, sender, note):
        """
        Args:
            sender: who ordered.
            note: of the order.

        Returns:
            Its kind and its values. A copy of an earlier turn is used again unless the order was changed since. It stays until the changed one is complete.
        """
        home = self.book.home(note)
        copy, draft = home / "order", home / "draft"
        with (
            Folder.at(sender.folder) as place,
            place.below(ORDERS) as orders,
            orders.below(note.order) as order,
        ):
            found, _ = listing(order, self.settings.order_most, "")
            mark = mark_of(order, found)
            if copy.exists() and mark == note.mark:
                return paper_of(copy, self.kinds)
            if note.gap and mark == note.gap_mark:
                raise Incomplete(note.gap)
            note.gap, note.gap_mark = "", mark
            shutil.rmtree(draft, ignore_errors=True)
            draft.mkdir()
            take(order, found, draft, self.station.pulse)
        kind, paper = paper_of(draft, self.kinds)
        for old in (home / "pieces", copy):
            shutil.rmtree(old, ignore_errors=True)
        note.mark, note.made = mark, 0
        note.size = sum(size for size, _ in found.values())
        self.book.keep(note)
        settle(draft)
        draft.rename(copy)
        return kind, paper

    def make(self, note, kind, paper):
        """
        Args:
            note: of the order.
            kind: of work.
            paper: the values of the order.

        Returns:
            What was done and the files of the result.
        """
        home = self.book.home(note)
        card = kind.card and note.card and self.computer.has_card()
        try:
            self.work(note, kind, paper, card)
        except Interrupted:
            raise
        except (OrderFailed, ComputerFault) as error:
            if not card:
                raise
            say(
                f"{note.sender}/{note.order} did not work with the graphics card: {error}"
            )
            note.card, note.made = False, 0
            card = False
            shutil.rmtree(home / "pieces", ignore_errors=True)
            try:
                self.work(note, kind, paper, card)
            except Interrupted:
                raise
            except ComputerFault:
                note.card = True
                raise
        report = {
            "kind": kind.name,
            "values": paper,
            "graphics_card": card,
            "sums_of_the_order": hashed(home / "order" / SUMS),
        }
        return report, sorted((home / "result").iterdir())

    def work(self, note, kind, paper, card):
        """
        Args:
            note: of the order.
            kind: of work.
            paper: the values of the order.
            card: whether the box gets the graphics card.
        """
        home = self.book.home(note)
        log = Log(home / "log.txt", self.settings.log_bytes)
        box, pieces = Box(kind, card, log, self.computer), home / "pieces"
        pieces.mkdir(exist_ok=True)
        spans, worked = kind.spans(paper), False
        for number, (first, many) in enumerate(spans):
            target, self.before, self.share, self.parcel = (
                pieces / f"{first:09}",
                number / len(spans),
                1 / len(spans),
                None,
            )
            if target.exists():
                continue
            if worked:
                self.make_room()
            self.run(note, box, ("piece", first, many), target)
            worked = True
        self.before, self.share = (1, 0) if spans else (0, 1)
        self.run(note, box, ("make",), home / "result")

    def make_room(self):
        if self.station.others():
            raise MakeRoom
        if reason := self.computer.wait():
            raise Busy(reason)

    def run(self, note, box, words, target):
        """
        Args:
            note: of the order.
            box: does the work.
            words: what the box is told.
            target: the folder that gets its files; it is there only when all went well.
        """
        home, limits, piece = self.book.home(note), box.kind.limits, words[0] == "piece"
        left = limits["minutes"] * 60 - note.used_seconds
        if left <= 0:
            raise OrderFailed(
                f"the whole work takes longer than {limits['minutes']} minutes"
            )
        draft = home / "draft"
        for old in (draft, target):
            shutil.rmtree(old, ignore_errors=True)
        draft.mkdir()
        self.parcel = parcel = Parcel(
            draft,
            lambda name: box.kind.takes(name, piece),
            limits["output_gigabytes"] * 10**9,
            limits["output_files"],
        )
        parcel.size = note.made if piece else 0
        mounts = {home / "order": "/order"}
        if box.kind.pieces and not piece:
            mounts[home / "pieces"] = "/pieces"
        start = time.monotonic()
        try:
            seconds = min(left, limits["run_minutes"] * 60)
            box.run(Task(mounts, words, seconds), parcel, self.station.pulse)
        finally:
            note.used_seconds += time.monotonic() - start - box.stood
            self.book.keep(note)
        settle(draft)
        draft.rename(target)
        note.made = parcel.size
        self.book.keep(note)

import shutil
import time

from transcendental_computer.machine.box import (
    Box,
    ComputerFault,
    Interrupted,
    Killed,
    Log,
    OrderFailed,
    OutOfTime,
    Parcel,
    Task,
)
from transcendental_computer.machine.work import MAKE, PIECE, Run
from transcendental_computer.machine.works import STOPPED
from transcendental_computer.orders.answers import say
from transcendental_computer.orders.kind import orderable
from transcendental_computer.orders.note import MOST_FALLS
from transcendental_computer.orders.order import (
    SUMS,
    Cancelled,
    Incomplete,
    listing,
    mark_of,
    paper_of,
    take,
)
from transcendental_computer.orders.result import hashed
from transcendental_computer.orders.safe import Folder, settle
from transcendental_computer.senders import ORDERS

CARD_FAULT = "the big computer had a fault while it worked with the graphics card"


def fell(times):
    """
    Args:
        times: how often in a row the computer went down during the same order.

    Returns:
        The end of this order, with the sentence for the sender.
    """
    return OrderFailed(
        f"the big computer went down {times} times in a row while it worked on this order"
    )


def copied(order, found, draft, pulse):
    """
    Args:
        order: the folder of the sender, open.
        found: its files, as they were listed.
        draft: gets the copy; nothing of it stays when it does not get whole.
        pulse: called while files are copied, says whether the order was cancelled.
    """
    shutil.rmtree(draft, ignore_errors=True)
    draft.mkdir()
    whole = False
    try:
        take(order, found, draft, pulse)
        whole = True
    finally:
        if not whole:
            shutil.rmtree(draft, ignore_errors=True)


def count_end(work):
    """
    Args:
        work: an order of which a box was ended from outside. A command of a sender can end its own box too, so it does not get new ones for ever.
    """
    note = work.note
    note.killed += work.kind.asks_owner
    if note.killed >= MOST_FALLS:
        raise OrderFailed(
            f"the box was ended {note.killed} times before the command was done, by the command itself or by something else"
        )


class Maker:
    def __init__(self, computer, kinds, book, works):
        """
        Args:
            computer: holds the settings and says whether it has a graphics card.
            kinds: all kinds of work, by name.
            book: the notes about all orders.
            works: all orders that are worked on now, with their boxes.
        """
        self.computer, self.kinds = computer, kinds
        self.book, self.works = book, works

    def kinds_of(self, sender):
        """
        Args:
            sender: with everything the owner allowed it.

        Returns:
            The kinds it may order at this moment, by name.
        """
        image = self.computer.settings.task_image
        return orderable(self.kinds, image, sender.kinds)

    def fetch(self, work, pulse):
        """
        Args:
            work: an order that gets its turn.
            pulse: called while files are copied, says whether the order was cancelled.

        Returns:
            Its kind and its values. A copy of an earlier turn is used again unless the order was changed since. It stays until the changed one is complete.
        """
        note, home = work.note, work.home
        kinds = self.kinds_of(work.sender)
        copy, draft = home / "order", home / "draft"
        with (
            Folder.at(work.sender.folder) as place,
            place.below(ORDERS) as orders,
            orders.below(note.order) as order,
        ):
            found, _ = listing(order, self.computer.settings.order_most, "")
            mark = mark_of(order, found)
            if copy.exists() and mark == note.mark:
                return paper_of(copy, kinds)
            if note.gap and mark == note.gap_mark:
                raise Incomplete(note.gap)
            note.gap, note.gap_mark = "", mark
            copied(order, found, draft, pulse)
        kind, paper = paper_of(draft, kinds)
        for old in (home / "pieces", copy):
            shutil.rmtree(old, ignore_errors=True)
        note.mark, note.made = mark, 0
        note.card, note.card_fault = True, ""
        note.falls = note.card_falls = note.killed = 0
        note.size = sum(size for size, _ in found.values())
        self.book.keep(note)
        settle(draft)
        draft.rename(copy)
        return kind, paper

    def prepare(self, work, kind, paper):
        """
        Args:
            work: an order that gets its turn.
            kind: of work.
            paper: the values of the order.
        """
        note, card = work.note, kind.card
        if note.card and note.card_falls >= MOST_FALLS:
            self.leave_card(work, fell(note.card_falls))
        (work.home / "pieces").mkdir(exist_ok=True)
        shutil.rmtree(work.home / "drafts", ignore_errors=True)
        work.take(kind, paper, card and note.card and self.computer.has_card())

    def begin(self, work):
        """
        Args:
            work: an order for which one more box begins.
        """
        note, limits, (words, target) = work.note, work.kind.limits, work.next()
        left = limits["minutes"] * 60 - work.spent()
        if left <= 0:
            raise OrderFailed(
                f"the whole work takes longer than {limits['minutes']} minutes{note.lost}"
            )
        if not work.card and not work.runs and note.falls >= MOST_FALLS:
            raise fell(note.falls)
        draft = work.home / "drafts" / target.name
        for old in (draft, target):
            shutil.rmtree(old, ignore_errors=True)
        draft.mkdir(parents=True)
        parcel = self.parcel(work, draft, words[0] == PIECE)
        log = Log(work.home / "log.txt", self.computer.settings.log_bytes)
        box = Box(work.kind, work.card, log, self.computer)
        seconds = min(left, limits["run_minutes"] * 60)
        last = seconds == left
        run = Run(box, parcel, words, target, draft, last, time.monotonic())
        work.runs.append(run)
        try:
            note.served = time.time()
            note.take_off(work.card)
            self.book.keep(note)
            self.works.divide()
            told = work.kind.told(words, work.paper)
            task = Task(self.mounts(work, words), told, seconds)
            box.run(task, parcel, self.works.ready)
            run.started = True
        except (OrderFailed, ComputerFault, OSError) as error:
            run.fault = error

    @staticmethod
    def parcel(work, draft, piece):
        """
        Args:
            work: an order.
            draft: the folder that gets the files of one box.
            piece: whether the box makes a piece. All pieces of an order have one limit together.

        Returns:
            What takes the files of the box.
        """
        kind, limits = work.kind, work.kind.limits
        parcel = Parcel(
            draft,
            lambda name: kind.takes(name, piece),
            limits["output_gigabytes"] * 10**9,
            limits["output_files"],
        )
        if piece:
            parcel.beside = lambda: work.bytes_beside(parcel)
        return parcel

    @staticmethod
    def mounts(work, words):
        """
        Args:
            work: an order.
            words: what the box is told.

        Returns:
            The folders on this computer that the box sees, and where it finds them.
        """
        mounts = {work.home / "order": "/order"}
        if work.kind.pieces and words[0] == MAKE:
            mounts[work.home / "pieces"] = "/pieces"
        return mounts

    def collect(self, work):
        """
        Args:
            work: an order; what its ended boxes made is taken over.
        """
        for run in [each for each in work.runs if each.over]:
            try:
                self.finish(work, run)
            except (OrderFailed, ComputerFault, Cancelled, OSError) as error:
                work.fail(error, run.box.card)
        if work.leaving and not work.runs:
            self.leave_card(work, work.leaving)
            work.card, work.leaving, work.left_card = False, None, True
            work.begin_anew()

    def finish(self, work, run):
        """
        Args:
            work: an order; it gets the seconds of this run, also when that was interrupted.
            run: one of its boxes, which ended. Its files are there only when all went well.
        """
        note, seconds, good = work.note, run.seconds(), False
        note.used_seconds += seconds
        try:
            run.box.finish(run.fault or (None if run.started else Interrupted(STOPPED)))
            settle(run.draft)
            run.draft.rename(run.target)
            good = True
        except Interrupted as error:
            note.lost_seconds += seconds
            if isinstance(error, Killed):
                count_end(work)
            raise
        except OutOfTime as error:
            raise OutOfTime(f"{error}{note.lost if run.last else ''}") from error
        finally:
            self.put_away(work, run, good)

    def put_away(self, work, run, good):
        """
        Args:
            work: an order.
            run: one of its boxes, which ended.
            good: whether it did its work; otherwise nothing of it stays.
        """
        note = work.note
        work.runs.remove(run)
        note.land()
        if good:
            self.accept(work, run)
        else:
            shutil.rmtree(run.draft, ignore_errors=True)
        if work.runs:
            note.take_off(work.card)
        self.book.keep(note)

    @staticmethod
    def accept(work, run):
        """
        Args:
            work: an order.
            run: one of its boxes, which did its work.
        """
        work.note.proved()
        if run.words[0] == PIECE:
            work.note.made += run.parcel.size
        else:
            work.note.made, work.done = run.parcel.size, True

    def report(self, work):
        """
        Args:
            work: an order that is done.

        Returns:
            What was done and the files of the result.
        """
        report = {
            "kind": work.kind.name,
            "values": work.paper,
            "graphics_card": work.card,
            "graphics_card_fault": work.note.card_fault,
            "sums_of_the_order": hashed(work.home / "order" / SUMS),
        }
        return report, sorted((work.home / "result").iterdir())

    @staticmethod
    def leave_card(work, error):
        """
        Args:
            work: an order; from now on the processor does its work, from the first piece.
            error: what went wrong with the card. Only what the order itself caused is told to the sender.
        """
        note, pieces = work.note, work.home / "pieces"
        say(f"{note.sender}/{note.order} did not work with the graphics card: {error}")
        note.card, note.made = False, 0
        note.card_fault = str(error) if isinstance(error, OrderFailed) else CARD_FAULT
        shutil.rmtree(pieces, ignore_errors=True)
        pieces.mkdir()

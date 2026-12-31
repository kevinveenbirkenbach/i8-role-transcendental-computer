import time
from dataclasses import dataclass
from pathlib import Path

from transcendental_computer.machine.box import (
    LATE,
    Box,
    ComputerFault,
    Interrupted,
    OrderFailed,
    OutOfTime,
    Parcel,
)
from transcendental_computer.orders.order import Cancelled

PIECE, MAKE = "piece", "make"
TELLS = 0.02


@dataclass(eq=False)
class Run:
    box: Box
    parcel: Parcel
    words: tuple
    target: Path
    draft: Path
    last: bool
    begun: float
    started: bool = False
    fault: Exception | None = None
    asleep: bool = False

    @property
    def over(self):
        """Returns: whether the box has nothing more to do, also because it never began."""
        return self.fault is not None or not self.started or self.box.over

    def seconds(self):
        """Returns: how long the box worked until now or until its end, as if it had all cores of its kind and never stood still."""
        now = time.monotonic() if self.box.ended is None else self.box.ended
        return now - self.begun - self.box.rested(now)


class Work:
    def __init__(self, sender, note, home):
        """
        Args:
            sender: who ordered.
            note: of the order. Everything about its boxes, its time and its end stays in here, so no other order can touch it.
            home: the folder of this order on this computer.
        """
        self.sender, self.note, self.home = sender, note, home
        self.kind, self.paper, self.card, self.spans = None, None, False, []
        self.runs, self.ending, self.leaving = [], None, None
        self.left_card, self.done = False, False
        self.cancelled, self.handing_over = False, False
        self.paused, self.start, self.sentence = False, (0, 0), ""

    def take(self, kind, paper, card):
        """
        Args:
            kind: of work.
            paper: the values of the order.
            card: whether its boxes get the graphics card.
        """
        self.kind, self.paper, self.card = kind, paper, card
        self.spans = kind.spans(paper)
        self.begin_anew()

    def begin_anew(self):
        """Returns: nothing; how fast the work goes is measured from now on."""
        self.start = self.share(), self.spent()

    def left(self):
        """
        Returns:
            How many seconds the rest takes at the speed so far, or nothing as long as too little is done to tell.
        """
        share, spent = self.share(), self.spent()
        done, took = share - self.start[0], spent - self.start[1]
        speed = sum(run.box.speed for run in self.runs if not run.over)
        if done < TELLS or not speed:
            return None
        return (1 - share) * took / done / speed

    @property
    def asleep(self):
        """
        Returns:
            The boxes that stand still although the pause of the order is over; they go on when there is room beside the others.
        """
        return [
            run for run in self.runs if run.asleep and not (self.paused or run.over)
        ]

    @property
    def awake(self):
        """Returns: the boxes that work; those of an order the owner paused stand still and need no core."""
        return [run for run in self.runs if not (self.paused or run.asleep)]

    @property
    def boxes(self):
        """Returns: the boxes that need cores now or will in a moment."""
        return [run.box for run in self.awake if not (run.started and run.over)]

    def unwritten(self):
        """
        Returns:
            How many bytes the boxes of this order may still write. All pieces have one limit together, and the box that joins them has the same limit for itself once more.
        """
        most = self.kind.limits["output_gigabytes"] * 10**9
        written = sum(run.parcel.size - run.parcel.left for run in self.runs)
        joins = any(run.words[0] == MAKE for run in self.runs)
        return max(0, most - written - (0 if joins else self.note.made))

    def place_of(self, first):
        return self.home / "pieces" / f"{first:09}"

    def next(self):
        """
        Returns:
            What the next box is told and the folder that gets its files, or nothing when no further box can begin now.
        """
        if self.ending or self.leaving or self.done:
            return None
        working = {run.target for run in self.runs}
        for first, many in self.spans:
            target = self.place_of(first)
            if target not in working and not target.exists():
                return (PIECE, first, many), target
        return None if self.runs else ((MAKE,), self.home / "result")

    @property
    def joins(self):
        """Returns: whether all pieces are there and only have to be put together."""
        found = self.next() if self.spans else None
        return found is not None and found[0] == (MAKE,)

    def share(self):
        """Returns: how much of the work is done, from 0 to 1."""
        working = sum(run.parcel.percent for run in self.runs) / 100
        if not self.spans:
            return working
        ready = sum(self.place_of(first).exists() for first, _ in self.spans)
        return min(1, (ready + working) / len(self.spans))

    def spent(self):
        """Returns: how many seconds all boxes of this order worked, each counted with all cores of its kind, those that work now included."""
        return self.note.used_seconds + sum(run.seconds() for run in self.runs)

    def bytes_beside(self, parcel):
        """
        Args:
            parcel: of one piece.

        Returns:
            How many bytes all other pieces of this order hold.
        """
        others = (run.parcel.size for run in self.runs if run.parcel is not parcel)
        return self.note.made + sum(others)

    def watch_time(self):
        """Returns: nothing; the boxes end when all of them together used up the time of the order."""
        working = [run for run in self.runs if not run.over]
        if working and self.spent() > self.kind.limits["minutes"] * 60:
            for run in working:
                run.last = True
                run.box.stop(OutOfTime(LATE))

    def stop_boxes(self):
        for run in self.runs:
            if not run.over:
                run.box.stop(Cancelled())

    def cancel(self):
        self.cancelled, self.ending = True, Cancelled()
        self.stop_boxes()

    def fail(self, error, card):
        """
        Args:
            error: with which a box or a step of this order ended; the first one counts. After a fault of this computer the other boxes go on, so that their pieces are not lost.
            card: whether the graphics card may be to blame. Then the processor does the work.
        """
        if self.ending or self.leaving:
            return
        clean = isinstance(error, ComputerFault) and not isinstance(error, Interrupted)
        if card and (clean or isinstance(error, OrderFailed)):
            self.leaving = error
            self.stop_boxes()
            return
        if clean and self.left_card:
            self.note.card, self.note.card_fault = True, ""
        self.ending = error
        if isinstance(error, (OrderFailed, Cancelled)):
            self.stop_boxes()

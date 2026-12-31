import time
from collections import Counter

from transcendental_computer.machine.box import GIBIBYTE
from transcendental_computer.orders.line import last_served

FULL = "the results of this sender are too large together, it goes on when old ones are deleted"
ALONE = "after the computer went down, an order works alone until it is clear that it does no harm"


class Queue:
    def __init__(self, maker):
        """
        Args:
            maker: knows the computer, the notes, the kinds of work and what is worked on now.
        """
        self.computer, self.book, self.works = maker.computer, maker.book, maker.works
        self.kinds, self.known = maker.kinds, {}
        self.busy = self.full = ""

    @property
    def blocked(self):
        """Returns: why no further box began at the last try, or nothing."""
        return self.busy or self.full

    def may_begin(self, note):
        """
        Args:
            note: of an order that waits. It rests after a fault, and while its sender fills too much of the disk.

        Returns:
            Whether it could be worked on now.
        """
        if self.held_back(note):
            return False
        others = (each for each in self.book.of(note.sender) if each is not note)
        full = sum(each.made for each in others) > self.computer.settings.sender_bytes
        if full or note.reason == FULL:
            note.reason = FULL if full else ""
        return not full and note.aside_until <= time.time()

    def held_back(self, note):
        """
        Args:
            note: of an order.

        Returns:
            Whether the owner paused or cancelled it.
        """
        wish = self.book.wish(note)
        return wish.pause or wish.cancel

    def next(self):
        """Returns: the order for which a box can begin at this moment, or nothing."""
        self.busy = self.full = ""
        note = self.first()
        return note if note and self.has_room(note) else None

    def has_room(self, note):
        """
        Args:
            note: of the order that is the next one.

        Returns:
            Whether a box can begin for it. The first one has the rules for the computer alone, each further one those for boxes side by side. A box that sleeps after a pause goes before a new one.
        """
        many = len(self.works.awake)
        if many and self.apart(note):
            self.full = ALONE
        elif self.works.asleep:
            self.full = self.works.why
        elif many:
            self.full = self.computer.beside(
                many, self.works.kept(note, self.own(note))
            )
        else:
            self.busy = self.computer.wait()
        return not self.blocked

    def apart(self, note):
        """
        Args:
            note: of the order that is the next one.

        Returns:
            Whether it, or one that works, may have no box of another order beside it.
        """
        return note.careful or any(
            work.note.careful for work in self.works.all.values() if work.awake
        )

    def own(self, note):
        """
        Args:
            note: of the order that is the next one.

        Returns:
            How many bytes of memory its box may take. As long as its kind is not known, those of the largest one count.
        """
        known = note.kind in self.kinds
        kinds = [self.kinds[note.kind]] if known else self.kinds.values()
        return GIBIBYTE * max(kind.limits["memory_gigabytes"] for kind in kinds)

    def first(self):
        """
        Returns:
            The order that gets the next box, or nothing. An order whose pieces only have to be joined goes first, then what the owner moved to the front, then the sender with the fewest boxes, and of these the one who waits longest.
        """
        ready = [note for note in self.book.notes.values() if self.has_work(note)]
        served = last_served(self.book)
        boxes = Counter(
            key[0] for key, work in self.works.all.items() for _ in work.runs
        )

        def rank(note):
            work = self.works.of(note)
            finishes = work is not None and work.joins
            turn = (boxes[note.sender], served[note.sender], note.sender)
            first = not finishes, -self.book.wish(note).front
            return *first, *turn, work is None, note.seen, note.order

        return min(ready, key=rank, default=None)

    def has_work(self, note):
        """
        Args:
            note: of an order.

        Returns:
            Whether a further box could work on it now.
        """
        if note.over or note.sender not in self.known or self.held_back(note):
            return False
        work = self.works.of(note)
        if not work:
            return self.may_begin(note)
        most = self.computer.settings.order_cores
        return len(work.runs) < most and work.next() is not None

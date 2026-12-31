from dataclasses import dataclass

from transcendental_computer.machine import maker, works
from transcendental_computer.machine.box import BadOutput, Box, OrderFailed
from transcendental_computer.machine.works import Works

from ._case import StationCase


@dataclass(eq=False)
class Held:
    order: str
    words: tuple
    box: Box
    task: object
    parcel: object
    still: bool = False


class SideCase(StationCase):
    def setUp(self):
        super().setUp()
        self.places, self.held, self.steps = 3, {}, []
        self.faults, self.killed, self.clock = {}, [], 0
        self.patch(Box, "over", property(lambda box: box.name not in self.held))
        self.patch(Box, "tend", lambda box, hold: self.tend(box, hold))
        self.patch(Box, "finish", lambda box, fault: self.end_of(box, fault))
        self.patch(Works, "listen", lambda _works, seconds: self.listen(seconds))
        self.patch(works, "docker", lambda *words: self.killed.extend(words[2:]))
        self.patch(maker.time, "monotonic", lambda: self.clock)

    def box(self, box, task, parcel, _ready):
        order = next(iter(task.mounts)).parent.name
        self.boxes.append((order, *task.words))
        self.held[box.name] = Held(order, task.words, box, task, parcel)
        self.during(task.words)

    def tend(self, box, hold):
        self.held[box.name].still = hold
        if box.reason:
            del self.held[box.name]

    def end_of(self, box, fault):
        """
        Args:
            box: whose end the station wants to know.
            fault: that is known already, or nothing.
        """
        reason = fault or box.reason or self.faults.pop(box.name, None)
        if box.parcel:
            box.parcel.close()
        if reason:
            raise reason

    def listen(self, seconds):
        """
        Args:
            seconds: how long the station would wait; without any it only looks after its boxes while it does something else.
        """
        if not seconds:
            return
        self.clock += 1
        if self.steps:
            self.steps.pop(0)()
        else:
            self.end(next(iter(self.held.values())))

    def working(self):
        """Returns: what works at this moment, as pairs of the order and what its box was told."""
        return [(each.order, *each.words[:2]) for each in self.held.values()]

    def find(self, order, first):
        """
        Args:
            order: the name of an order.
            first: the number of the first picture of a piece, or nothing for the box that joins them.
        """
        words = ("make",) if first is None else ("piece", first)
        found = (
            each
            for each in self.held.values()
            if (each.order, *each.words[:2]) == (order, *words)
        )
        return next(found)

    def end(self, held, fault=None):
        """
        Args:
            held: a box that works; it ends now.
            fault: how it ends, or nothing when it did its work.
        """
        del self.held[held.box.name]
        held.box.parcel = held.parcel
        if fault:
            self.faults[held.box.name] = fault
            return
        if held.words[0] == "piece":
            name, data = "piece.h264", " ".join(map(str, held.words[1:])).encode()
        else:
            pieces = held.box.kind.pieces and {
                there: here for here, there in held.task.mounts.items()
            }["/pieces"].glob("*/piece.h264")
            name = held.box.kind.results[0]
            data = b"|".join(each.read_bytes() for each in sorted(pieces or []))
        try:
            held.parcel.feed(f"{name} {len(data)}\n".encode() + data)
        except BadOutput as error:
            self.faults[held.box.name] = OrderFailed(str(error))

    def then_end(self, order, first, fault=None):
        """
        Args:
            order: the name of an order.
            first: the number of the first picture of a piece, or nothing for the box that joins them.
            fault: how it ends, or nothing when it did its work.
        """
        self.steps.append(lambda: self.end(self.find(order, first), fault))

    def then(self, step):
        self.steps.append(step)

    def then_see(self, seen):
        """
        Args:
            seen: gets what works when its step comes.
        """
        self.steps.append(lambda: seen.append(self.working()))

    def film(self, sender, name):
        return (self.answer(sender, name) / "film.mp4").read_bytes()

from unittest import main

from transcendental_computer.machine.computer import Kept
from transcendental_computer.orders import wish
from transcendental_computer.orders.queue import ALONE

from .._side import SideCase


class TestQueue(SideCase):
    def setUp(self):
        super().setUp()
        self.pi, self.zero = self.sender("pi"), self.sender("zero")
        self.asked = []

    def computer(self):
        computer = super().computer()

        def beside(many, kept):
            self.asked.append((many, kept))
            return "" if many < self.places else "all places are taken"

        computer.beside = beside
        return computer

    def test_what_the_boxes_of_another_order_may_still_take_is_kept_for_them(self):
        limits = self.kinds["film"].limits
        memory, disk = limits["memory_gigabytes"], limits["output_gigabytes"]
        self.put(self.pi, "one", pictures=1500)
        self.places = 2

        def write():
            parcel = self.find("one", 0).parcel
            parcel.size, parcel.left = 5 * 10**9, 2 * 10**9
            self.put(self.zero, "two", pictures=1000)
            self.asked.clear()
            self.places = 3
            self.station.look()

        def undo():
            parcel = self.find("one", 0).parcel
            parcel.size = parcel.left = 0

        self.then(write)
        self.then(undo)
        self.work()
        self.assertEqual(
            self.asked[0],
            (
                2,
                Kept(memory * 2**30, 2 * memory * 2**30, (disk - 3) * 10**9),
            ),
        )

    def test_an_order_of_an_unknown_kind_counts_as_the_largest_one(self):
        self.put(self.pi, "one", pictures=1000)
        self.station.look()
        note, queue = self.station.book.notes["pi", "one"], self.station.queue
        limits = [kind.limits["memory_gigabytes"] for kind in self.kinds.values()]
        self.assertEqual(
            queue.own(note), self.kinds["film"].limits["memory_gigabytes"] * 2**30
        )
        note.kind = ""
        self.assertEqual(queue.own(note), max(limits) * 2**30)

    def test_a_box_that_goes_on_asks_for_what_it_may_still_take(self):
        self.put(self.pi, "one", pictures=10)
        self.put(self.zero, "two", pictures=10)
        self.places, seen = 2, []

        def hold(pause):
            home = self.station.book.home(self.station.book.notes["pi", "one"])
            wish.write(home, wish.Wish(pause=pause))
            self.station.look()
            self.asked.clear()

        self.then(lambda: hold(True))
        self.then(lambda: hold(False))
        self.then(lambda: seen.append(self.asked[0]))
        self.work()
        limits = self.kinds["film"].limits
        memory = limits["memory_gigabytes"] * 2**30
        disk = limits["output_gigabytes"] * 10**9
        self.assertEqual(seen, [(1, Kept(memory, memory, disk))])

    def test_an_order_keeps_nothing_from_its_own_boxes(self):
        self.put(self.pi, "one", pictures=1500)
        self.work()
        self.assertGreater(len(self.asked), 1)
        self.assertEqual({(kept.memory, kept.disk) for _, kept in self.asked}, {(0, 0)})

    def test_while_a_careful_order_works_the_reason_is_named(self):
        self.put(self.pi, "one", pictures=1000)
        self.station.look()
        self.station.book.notes["pi", "one"].suspect = True
        self.put(self.zero, "two", pictures=10)
        seen = []
        self.then(lambda: seen.append((self.working(), self.station.queue.blocked)))
        self.work()
        self.assertEqual(seen, [([("one", "piece", 0)], ALONE)])

    def test_a_careful_order_waits_until_the_others_are_done(self):
        self.put(self.pi, "one", pictures=1000)
        seen = []

        def come():
            self.put(self.zero, "two", pictures=10)
            self.station.look()
            self.station.book.notes["zero", "two"].suspect = True

        self.then(come)
        self.then_end("one", 0)
        self.then(lambda: seen.append((self.working(), self.station.queue.blocked)))
        self.work()
        self.assertEqual(seen, [([("one", "piece", 500)], ALONE)])


if __name__ == "__main__":
    main()

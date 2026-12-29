import dataclasses
import os
from unittest import TestCase, main

from transcendental_computer.machine.box import ComputerFault, OrderFailed
from transcendental_computer.orders.line import in_turn

from .._case import DAY, StationCase


class TestInTurn(TestCase):
    def test_the_senders_come_one_after_the_other(self):
        waiting = {"a": ["a1", "a2", "a3"], "b": ["b1"], "c": []}
        self.assertEqual(
            in_turn(waiting, {}), [("a", "a1"), ("b", "b1"), ("a", "a2"), ("a", "a3")]
        )
        self.assertEqual(in_turn(waiting, {"a": 5})[0], ("b", "b1"))


class TestSeveralSenders(StationCase):
    def setUp(self):
        super().setUp()
        self.one, self.two = self.sender("one"), self.sender("two")

    def test_the_second_sender_is_second_after_ten_orders_of_the_first(self):
        for number in range(10):
            self.put(self.one, f"a{number}", pictures=10)
        self.during = lambda _: (
            self.put(self.two, "b", pictures=10) if len(self.boxes) == 1 else None
        )
        self.work()
        self.assertEqual(self.worked()[:3], ["a0", "b", "a1"])
        self.assertEqual(len(self.worked()), 11)

    def test_a_long_film_makes_room_and_loses_no_piece(self):
        self.put(self.one, "long", pictures=2000)
        self.during = lambda _: (
            self.put(self.two, "short", pictures=10) if len(self.boxes) == 2 else None
        )
        self.work()
        self.assertEqual(self.worked(), ["long", "short", "long"])
        self.assertEqual(
            [words[2] for words in self.boxes if words[:2] == ("long", "piece")],
            [0, 500, 1000, 1500],
        )
        self.assertEqual(
            [
                self.status(self.one, "long")["state"],
                self.status(self.two, "short")["state"],
            ],
            ["done", "done"],
        )

    def test_a_long_film_does_not_make_room_for_its_own_sender(self):
        self.put(self.one, "long", pictures=2000)
        self.put(self.one, "short", pictures=10)
        self.work()
        self.assertEqual(self.worked(), ["long", "short"])

    def test_no_order_keeps_the_next_one_from_its_result(self):
        for name in ("a", "b", "c", "d"):
            self.put(self.one, name, pictures=10)
        (self.one.folder / "orders/a/index.html").unlink()
        faults = {
            "b": OrderFailed("the page is broken"),
            "c": ComputerFault("no memory"),
        }

        def fault(_words):
            name = self.boxes[-1][0]
            if name in faults:
                raise faults[name]

        self.during = fault
        self.work()
        self.assertEqual(
            [self.status(self.one, name)["state"] for name in ("a", "b", "c", "d")],
            ["waiting", "failed", "waiting", "done"],
        )

    def test_after_a_crash_others_come_first(self):
        self.put(self.one, "deadly", pictures=10)
        self.put(self.one, "good", pictures=10)
        self.during = lambda _: (_ for _ in ()).throw(KeyboardInterrupt)
        with self.assertRaises(KeyboardInterrupt):
            self.work()
        self.during = lambda _: None
        self.start()
        self.work()
        self.assertEqual(self.worked(), ["deadly", "good"])

    def test_a_broken_folder_of_one_sender_does_not_stop_the_others(self):
        self.put(self.two, "good", pictures=10)
        (self.one.folder / "orders").rmdir()
        self.work()
        self.assertEqual(self.status(self.two, "good")["state"], "done")

    def test_more_orders_than_allowed_come_later_and_the_sender_is_told(self):
        self.settings = dataclasses.replace(self.settings, sender_orders=2)
        self.start()
        for name in ("a", "b", "c"):
            self.put(self.one, name, pictures=10)
        self.work()
        self.assertEqual(self.worked(), ["a", "b"])
        self.assertIn('"c"', (self.one.folder / "notice.json").read_text("utf-8"))
        self.station.book.notes["one", "a"].delete_on = "2000-01-01"
        self.later = DAY
        self.work()
        self.assertEqual(self.worked(), ["a", "b", "c"])

    def test_orders_that_are_too_large_together_are_refused(self):
        self.settings = dataclasses.replace(self.settings, sender_bytes=1000)
        self.start()
        self.put(self.one, "a", pictures=10)
        (self.put(self.one, "b", pictures=10) / "large").write_bytes(b"x" * 900)
        self.put(self.two, "c", pictures=10)
        self.work()
        states = [
            self.status(*each)["state"]
            for each in ((self.one, "a"), (self.one, "b"), (self.two, "c"))
        ]
        self.assertEqual(states, ["done", "failed", "done"])

    def test_the_order_of_a_removed_sender_is_dropped(self):
        self.put(self.one, "a", pictures=10)
        self.put(self.two, "b", pictures=10)
        self.busy = "x"
        self.turns(1)
        self.senders.remove(self.one)
        self.busy = ""
        self.work()
        self.assertEqual(self.worked(), ["b"])

    def test_a_name_that_is_no_text_does_not_stop_the_others(self):
        os.mkdir(os.fsencode(self.one.folder / "orders") + b"/\xff")
        self.put(self.one, "a", pictures=10)
        self.put(self.two, "b", pictures=10)
        self.work()
        states = [
            self.status(*each)["state"] for each in ((self.one, "a"), (self.two, "b"))
        ]
        self.assertEqual(states, ["done", "done"])

    def test_results_that_are_too_large_together_let_only_their_sender_wait(self):
        for sender, name in ((self.one, "a"), (self.one, "b"), (self.two, "c")):
            self.put(sender, name, pictures=10)
        self.turns(1)
        note = self.station.book.notes["one", "a"]
        self.assertEqual(note.made, 4)
        note.made = self.settings.sender_bytes + 1
        self.work()
        self.assertEqual(self.status(self.two, "c")["state"], "done")
        self.station.look()
        self.assertRegex(self.status(self.one, "b")["sentence"], "too large together")
        note.delete_on = "2000-01-01"
        self.station.look()
        self.work()
        self.assertEqual(self.status(self.one, "b")["state"], "done")


if __name__ == "__main__":
    main()

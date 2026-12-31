import dataclasses
import json
import random
from unittest import main, mock

from transcendental_computer.machine import maker
from transcendental_computer.machine.box import (
    ComputerFault,
    Interrupted,
    OrderFailed,
)
from transcendental_computer.orders.order import Cancelled

from ._case import MINUTE
from ._side import SideCase


class TestPlaces(SideCase):
    def setUp(self):
        super().setUp()
        self.pi, self.zero = self.sender("pi"), self.sender("zero")

    def test_a_long_film_runs_in_as_many_boxes_as_there_are_places(self):
        self.put(self.pi, "one", pictures=3000)
        seen = []
        self.then_see(seen)
        self.then_end("one", 500)
        self.then_see(seen)
        self.work()
        self.assertEqual(seen[0], [("one", "piece", each) for each in (0, 500, 1000)])
        self.assertEqual(seen[1], [("one", "piece", each) for each in (0, 1000, 1500)])
        self.assertEqual(self.status(self.pi, "one")["state"], "done")
        self.assertEqual(len(self.boxes), len(set(self.boxes)))

    def test_the_film_is_the_same_with_one_box_and_with_several_in_any_order(self):
        films, chance = [], random.Random(3)
        for places in (1, 2, 4, 4, 4, 4):
            name = f"film{len(films)}"
            self.places = places
            self.put(self.pi, name, pictures=3700)

            def end_any():
                self.end(chance.choice(list(self.held.values())))

            self.steps = [end_any] * 9
            self.work()
            films.append(self.film(self.pi, name))
        self.assertEqual(films[0].split(b"|")[0], b"0 500")
        self.assertEqual(films[0].split(b"|")[-1], b"3500 200")
        self.assertEqual(set(films), {films[0]})

    def test_the_pieces_are_joined_only_when_all_are_there(self):
        self.put(self.pi, "one", pictures=1500)
        seen = []
        self.then_end("one", 1000)
        self.then_end("one", 0)
        self.then_see(seen)
        self.then_end("one", 500)
        self.then_see(seen)
        self.work()
        self.assertEqual(seen, [[("one", "piece", 500)], [("one", "make")]])

    def test_two_senders_work_at_the_same_time_and_share_the_places(self):
        self.places = 4
        self.put(self.pi, "one", pictures=5000)
        seen = []
        self.then(lambda: self.put(self.zero, "two", pictures=5000))
        for first in (0, 500, 1000):
            self.then_end("one", first)
            self.then_see(seen)
        self.work()
        self.assertEqual(
            [sorted(each[0] for each in now) for now in seen],
            [
                ["one", "one", "one", "two"],
                ["one", "one", "two", "two"],
                ["one", "one", "two", "two"],
            ],
        )
        for sender, name in ((self.pi, "one"), (self.zero, "two")):
            self.assertEqual(self.status(sender, name)["state"], "done")

    def test_an_order_with_work_for_one_box_leaves_the_other_places_to_the_next(self):
        for name in ("a", "b", "c", "d"):
            self.put(self.pi, name, pictures=10)
        seen = []
        self.then_see(seen)
        self.work()
        self.assertEqual([each[0] for each in seen[0]], ["a", "b", "c"])
        self.assertEqual(
            [self.status(self.pi, name)["state"] for name in "abcd"], ["done"] * 4
        )

    def test_without_room_no_further_box_begins_and_the_running_one_goes_on(self):
        self.put(self.pi, "one", pictures=1000)
        self.places, seen = 1, []
        self.then_see(seen)
        self.then(lambda: setattr(self, "places", 2))
        self.then_see(seen)
        self.work()
        self.assertEqual([len(each) for each in seen], [1, 2])

    def test_the_status_of_each_order_holds_its_own_progress(self):
        self.put(self.pi, "one", pictures=1000)
        self.put(self.zero, "two", pictures=10)

        def half():
            self.find("one", 0).parcel.percent = 50
            self.find("two", 0).parcel.percent = 80
            self.station.look()
            seen.extend(
                self.status(sender, name)["percent"]
                for sender, name in ((self.pi, "one"), (self.zero, "two"))
            )

        seen = []
        self.then(half)
        self.work()
        self.assertEqual(seen, [25, 80])

    def test_the_computer_hears_of_each_box_that_begins(self):
        self.put(self.pi, "one", pictures=1500)
        heard = []
        self.station.computer.begun = lambda: heard.append(len(self.boxes))
        self.work()
        self.assertEqual(heard, [1, 2, 3, 4])


class TestApart(SideCase):
    def setUp(self):
        super().setUp()
        self.pi, self.zero = self.sender("pi"), self.sender("zero")
        self.places = 4
        self.one = self.put(self.pi, "one", pictures=1000)
        self.two = self.put(self.zero, "two", pictures=1000)

    def states(self):
        return (
            self.status(self.pi, "one")["state"],
            self.status(self.zero, "two")["state"],
        )

    def note(self, sender, name):
        return self.station.book.notes[sender.name, name]

    def test_an_order_that_fails_ends_its_own_boxes_alone(self):
        seen = []
        self.then_end("one", 0, OrderFailed("the page is broken"))
        self.then(lambda: None)
        self.then_see(seen)
        self.work()
        self.assertEqual({each[0] for each in seen[0]}, {"two"})
        self.assertEqual(self.states(), ("failed", "done"))
        self.assertEqual(self.status(self.pi, "one")["sentence"], "the page is broken")
        self.assertEqual(self.status(self.zero, "two")["sentence"], "")

    def test_an_order_that_is_cancelled_ends_its_own_boxes_alone(self):
        def cancel():
            (self.one / "CANCEL").touch()
            self.station.look()

        self.then(cancel)
        self.work()
        self.assertEqual(self.states(), ("cancelled", "done"))
        self.assertEqual(
            [words for words in self.boxes if words[0] == "one"],
            [("one", "piece", 0, 500), ("one", "piece", 500, 500)],
        )

    def test_a_sender_that_goes_takes_only_its_own_boxes_along(self):
        def go():
            self.senders.remove(self.pi)
            self.station.look()

        self.then(go)
        self.work()
        self.assertEqual(self.status(self.zero, "two")["state"], "done")
        self.assertNotIn(("pi", "one"), self.station.book.notes)

    def test_a_fault_of_the_computer_lets_the_other_pieces_of_the_order_end(self):
        self.then_end("one", 0, Interrupted("docker was restarted"))
        self.then_end("one", 500)
        self.work()
        self.assertEqual(self.states()[1], "done")
        self.assertEqual(self.note(self.pi, "one").state, "waiting")
        self.later += self.settings.fault_seconds + 1
        self.work()
        self.assertEqual(self.states(), ("done", "done"))
        self.assertEqual(
            [words[2] for words in self.boxes if words[:2] == ("one", "piece")],
            [0, 500, 0],
        )

    def test_the_time_of_each_order_is_that_of_its_own_boxes(self):
        def later(seconds):
            self.clock += seconds

        self.then(lambda: later(100))
        self.then_end("one", 0)
        self.then_end("one", 500)
        self.then(lambda: later(1000))
        self.then_end("one", None)
        self.then_end("two", 0)
        self.then_end("two", 500)
        self.work()
        one = self.report(self.pi, "one")["seconds_of_work"]
        two = self.report(self.zero, "two")["seconds_of_work"]
        self.assertAlmostEqual(one, 100 + 100 + 1000, delta=20)
        self.assertAlmostEqual(two, 1100 + 1100, delta=20)

    def test_all_boxes_of_an_order_share_its_time_and_not_that_of_others(self):
        film = self.kinds["film"]
        limits = film.limits | {"minutes": 60, "run_minutes": 60}
        self.kinds["film"] = dataclasses.replace(film, limits=limits)
        self.start()

        def late():
            self.clock += 31 * MINUTE

        self.then_end("two", 0)
        self.then(late)
        self.work()
        self.assertEqual(self.states(), ("failed", "done"))
        self.assertIn("in the time it has", self.status(self.pi, "one")["sentence"])

    def test_all_pieces_of_an_order_share_its_room_and_not_that_of_others(self):
        self.kinds["film"].limits["output_gigabytes"] = 3

        def grow():
            for order, first in (("one", 0), ("one", 500), ("two", 0)):
                self.find(order, first).parcel.size = 2 * 10**9

        self.then(grow)
        self.work()
        self.assertEqual(self.states(), ("failed", "done"))
        self.assertIn("larger than 3 GB", self.status(self.pi, "one")["sentence"])

    def test_a_card_that_fails_one_piece_leaves_none_of_its_pieces_behind(self):
        self.card, cards = True, []
        self.during = lambda _: cards.append(list(self.held.values())[-1].box.card)
        self.then_end("one", 500)
        self.then_end("one", 0, OrderFailed("no card for the page"))
        self.work()
        self.assertEqual(self.states(), ("done", "done"))
        by_card = [
            (words[2], card)
            for words, card in zip(self.boxes, cards, strict=True)
            if words[:2] == ("one", "piece")
        ]
        self.assertEqual(by_card, [(0, True), (500, True), (0, False), (500, False)])
        self.assertEqual(
            [
                self.report(sender, name)["graphics_card"]
                for sender, name in ((self.pi, "one"), (self.zero, "two"))
            ],
            [False, True],
        )

    def test_a_card_that_fails_ends_the_other_pieces_of_the_order_at_once(self):
        self.card, beside = True, []
        self.then(lambda: beside.append(self.find("one", 500).box))
        self.then_end("one", 0, OrderFailed("no card for the page"))
        self.work()
        self.assertIsInstance(beside[0].reason, Cancelled)
        self.assertEqual(self.states(), ("done", "done"))


class TestCrash(SideCase):
    def setUp(self):
        super().setUp()
        self.pi, self.zero = self.sender("pi"), self.sender("zero")
        self.put(self.pi, "one", pictures=1000)
        self.put(self.zero, "two", pictures=1000)

    def note(self, sender, name):
        return self.station.book.notes[sender, name]

    def crash(self):
        """
        Returns:
            Nothing; the computer goes down after the steps that are planned and starts again. Only what is on the disk is left.
        """

        def down():
            raise KeyboardInterrupt

        self.then(down)
        with self.assertRaises(KeyboardInterrupt):
            self.work()
        self.held.clear()
        self.start()
        self.later += self.settings.fault_seconds + 1

    def falls(self):
        return [
            (note.falls, note.careful)
            for note in (self.note("pi", "one"), self.note("zero", "two"))
        ]

    def test_a_crash_is_charged_to_no_order_when_two_worked(self):
        self.crash()
        self.assertEqual(self.falls(), [(0, True), (0, True)])

    def test_after_it_each_order_shows_alone_that_it_does_no_harm(self):
        self.crash()
        seen = []
        self.then_see(seen)
        self.then(lambda: self.end(next(iter(self.held.values()))))
        self.then_see(seen)
        self.then(lambda: self.end(next(iter(self.held.values()))))
        self.then_see(seen)
        self.work()
        self.assertEqual([len(each) for each in seen], [1, 1, 2])
        self.assertNotEqual(seen[0][0][0], seen[1][0][0])
        self.assertEqual(self.falls(), [(0, False), (0, False)])

    def test_a_crash_of_an_order_alone_is_charged_to_this_one(self):
        self.crash()
        self.crash()
        self.assertEqual(sorted(self.falls()), [(0, True), (1, True)])

    def test_only_the_guilty_order_fails_in_the_end(self):
        for _ in range(20):
            if self.note_over("pi", "one"):
                break
            self.crash_with("one")
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "failed")
        self.assertIn(
            f"went down {maker.MOST_FALLS} times",
            self.status(self.pi, "one")["sentence"],
        )
        self.assertEqual(self.status(self.zero, "two")["state"], "done")
        self.assertLessEqual(self.crashes, maker.MOST_FALLS + 1)

    crashes = 0

    def note_over(self, sender, name):
        note = self.station.book.notes.get((sender, name))
        return note is not None and note.over

    def crash_with(self, guilty):
        """
        Args:
            guilty: the order whose boxes bring the computer down; boxes of others do their work.
        """

        def step():
            if guilty in {each.order for each in self.held.values()}:
                raise KeyboardInterrupt
            self.end(next(iter(self.held.values())))

        self.steps = [step] * 20
        try:
            self.work()
        except KeyboardInterrupt:
            self.crashes += 1
            self.held.clear()
            self.start()
            self.later += self.settings.fault_seconds + 1

    def test_the_boxes_of_one_order_together_are_one_fall(self):
        self.senders.remove(self.zero)
        self.crash()
        note = self.note("pi", "one")
        self.assertEqual((note.falls, note.careful), (1, True))

    def test_an_order_that_often_falls_beside_others_stays_alone(self):
        note = self.note_after(maker.MOST_FALLS)
        self.assertTrue(note.careful)
        note = self.note_after(1)
        self.assertFalse(note.careful)

    def note_after(self, crashes):
        """
        Args:
            crashes: how often the computer went down while other orders worked too.

        Returns:
            A note after that, when one of its boxes did its work alone.
        """
        self.station.look()
        note = dataclasses.replace(self.note("pi", "one"), shared_falls=0)
        for _ in range(crashes):
            note.take_off(card=True)
            note.crashed(beside=True)
        note.proved()
        self.assertEqual((note.falls, note.card_falls), (0, 0))
        return note

    def test_an_order_with_one_piece_left_still_counts_as_working(self):
        self.places = 4
        self.then_end("one", 0)
        self.crash()
        self.assertEqual(self.falls(), [(0, True), (0, True)])

    def test_a_second_crash_right_after_the_start_finds_no_old_flight(self):
        self.crash()
        papers = [
            json.loads(path.read_text("utf-8"))
            for path in self.settings.work.glob("*/*/note.json")
        ]
        self.assertEqual([each["flying"] for each in papers], ["", ""])


class TestStop(SideCase):
    def setUp(self):
        super().setUp()
        self.pi, self.zero = self.sender("pi"), self.sender("zero")

    def stop(self):
        raise SystemExit

    def test_a_stop_ends_all_boxes_and_after_the_start_no_piece_is_made_twice(self):
        self.places = 4
        self.put(self.pi, "one", pictures=1500)
        self.put(self.zero, "two", pictures=1500)
        self.then_end("one", 0)

        def end_and_stop():
            self.end(self.find("two", 0))
            self.clock += 100
            self.stop()

        self.then(end_and_stop)
        with self.assertRaises(SystemExit):
            self.work()
        self.assertEqual(set(self.killed), set(self.held))
        self.assertEqual(len(self.killed), 3)
        self.held.clear()
        for note in self.station.book.notes.values():
            self.assertEqual(
                (note.state, note.falls, note.flying, note.aside_until),
                ("waiting", 0, "", 0),
            )
            self.assertGreater(note.used_seconds, 100)
        before = len(self.boxes)
        self.start()
        self.work()
        for sender, name in ((self.pi, "one"), (self.zero, "two")):
            self.assertEqual(self.status(sender, name)["state"], "done")
            self.assertEqual(self.film(sender, name), b"0 500|500 500|1000 500")
            self.assertNotIn((name, "piece", 0, 500), self.boxes[before:])

    def test_after_a_fault_that_nobody_caught_no_box_works_unwatched(self):
        self.places = 4
        self.put(self.pi, "one", pictures=1000)
        self.put(self.zero, "two", pictures=1000)
        true_senders, held = self.station.senders, []

        def damage():
            held.extend(self.held)
            self.station.senders = mock.Mock(side_effect=ValueError("damaged"))
            self.station.look()

        self.then_end("one", 0)
        self.then(damage)
        with self.assertRaisesRegex(ValueError, "damaged"):
            self.work()
        self.assertEqual((set(self.killed), len(held)), (set(held), 3))
        self.assertEqual(self.station.works.all, {})
        for note in self.station.book.notes.values():
            self.assertEqual((note.state, note.falls, note.flying), ("waiting", 0, ""))
        self.held.clear()
        before, self.station.senders = len(self.boxes), true_senders
        self.work()
        for sender, name in ((self.pi, "one"), (self.zero, "two")):
            self.assertEqual(self.status(sender, name)["state"], "done")
        self.assertNotIn(("one", "piece", 0, 500), self.boxes[before:])

    def test_a_stop_between_two_steps_charges_no_fall(self):
        self.put(self.pi, "one", pictures=10)
        self.station.look()
        note = self.station.book.notes["pi", "one"]
        note.take_off(card=False)
        note.state = "running"
        self.station.stop()
        self.assertEqual((note.falls, note.flying, note.state), (0, "", "waiting"))

    def test_a_stop_while_an_order_is_copied_does_not_let_it_rest(self):
        self.put(self.pi, "one", pictures=10)
        self.patch(maker, "take", lambda *_: self.stop())
        with self.assertRaises(SystemExit):
            self.work()
        self.assertEqual(self.station.book.notes["pi", "one"].aside_until, 0)

    def test_a_fault_of_the_computer_in_one_step_leaves_the_other_order_working(self):
        self.put(self.pi, "one", pictures=1000)
        self.put(self.zero, "two", pictures=1000)
        self.then_end("one", 0, ComputerFault("no image"))
        self.work()
        self.assertEqual(self.status(self.zero, "two")["state"], "done")
        self.assertEqual(self.station.book.notes["pi", "one"].state, "waiting")


if __name__ == "__main__":
    main()

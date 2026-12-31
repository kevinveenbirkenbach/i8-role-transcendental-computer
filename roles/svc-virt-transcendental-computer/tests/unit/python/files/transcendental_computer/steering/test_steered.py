import json
import re
from datetime import UTC, datetime
from unittest import main, mock

from transcendental_computer.machine import maker
from transcendental_computer.machine.computer import PAUSED
from transcendental_computer.settings import load
from transcendental_computer.station import BY_OWNER, CANCELLED, HELD, SLEEPS

from .._case import FILES
from .._side import SideCase
from ._case import Steered


class SteeredCase(Steered, SideCase):
    def setUp(self):
        super().setUp()
        self.write_settings()
        self.pi, self.zero = self.sender("pi"), self.sender("zero")

    def computer(self):
        computer = super().computer()

        def refresh():
            computer.settings = load(self.etc)
            self.station.next_look = 0

        computer.refresh = refresh
        computer.stands_still = lambda: PAUSED if computer.settings.pause else ""
        return computer

    def then_say(self, *words):
        """
        Args:
            words: behind the command; the owner says them while boxes work, and the program looks at its orders after that.
        """

        def step():
            self.good(*words)
            self.station.look()

        self.then(step)

    def then_state(self, seen):
        """
        Args:
            seen: gets the answer of the command when its step comes.
        """

        def step():
            self.station.look()
            seen.append(self.good("state"))

        self.then(step)

    def then_still(self, seen):
        """
        Args:
            seen: gets the orders whose boxes stand still when its step comes, and those whose boxes work.
        """

        def step():
            seen.append(
                tuple(
                    {each.order for each in self.held.values() if each.still is still}
                    for still in (True, False)
                )
            )

        self.then(step)


class TestOrders(SteeredCase):
    def test_a_paused_order_stands_still_and_the_other_one_goes_on(self):
        self.places, seen, sentences = 2, [], []
        for sender, name in ((self.pi, "one"), (self.zero, "two")):
            self.put(sender, name, pictures=1000)
        self.then_say("order", "pause", "pi/one")
        self.then(lambda: None)
        self.then_still(seen)
        self.then_state(seen)
        self.then(
            lambda: sentences.extend(
                self.status(sender, name)["sentence"]
                for sender, name in ((self.pi, "one"), (self.zero, "two"))
            )
        )
        self.then(lambda: seen.append(self.working()))
        self.then_say("order", "go", "pi/one")
        self.then(lambda: None)
        self.then_still(seen)
        self.then(
            lambda: sentences.extend(
                (
                    self.status(self.pi, "one")["sentence"],
                    self.good("state")["running"][0]["sentence"],
                )
            )
        )
        self.then_end("two", 0)
        self.then(lambda: None)
        self.then_still(seen)
        self.then(lambda: seen.append(self.working()))
        self.work()
        self.assertEqual(seen[0], ({"one"}, {"two"}))
        self.assertEqual(sentences, [HELD, "", SLEEPS, SLEEPS])
        one, two = seen[1]["running"]
        self.assertEqual((one["state"], one["cores"]), ("paused", 0))
        self.assertEqual((two["state"], two["cores"]), ("running", 8))
        self.assertEqual((one["sentence"], two["sentence"]), (HELD, ""))
        self.assertEqual([each[0] for each in seen[2]], ["one", "two", "two"])
        self.assertEqual(seen[3], ({"one"}, {"two"}))
        self.assertEqual(seen[4], (set(), {"one", "two"}))
        self.assertEqual([each[0] for each in seen[5]], ["one", "two"])
        for sender, name in ((self.pi, "one"), (self.zero, "two")):
            self.assertEqual(self.status(sender, name)["state"], "done")

    def test_beside_a_careful_order_that_is_paused_others_may_work(self):
        self.places, seen = 2, []
        self.put(self.pi, "one", pictures=10)
        self.station.look()
        self.station.book.notes["pi", "one"].suspect = True
        self.put(self.zero, "two", pictures=10)
        self.then(lambda: seen.append(self.worked()))
        self.then_say("order", "pause", "pi/one")
        self.then(lambda: None)
        self.then(lambda: seen.append(self.worked()))
        self.then_say("order", "go", "pi/one")
        self.then(lambda: None)
        self.then_still(seen)
        self.work()
        self.assertEqual(seen, [["one"], ["one", "two"], ({"one"}, {"two"})])
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def test_boxes_that_go_on_come_one_by_one_and_before_new_ones(self):
        self.places, seen, begun = 2, [], []
        self.put(self.pi, "one", pictures=1000)
        self.then_say("order", "pause", "pi/one")

        def come():
            self.put(self.zero, "two", pictures=3000)
            self.station.look()

        def watch():
            self.station.computer.begun = lambda: begun.append(1)

        def see():
            now = [(*each.words[1:2], each.still) for each in self.held.values()]
            seen.append((now, len(begun)))

        self.then(come)
        self.then(watch)
        self.then_say("order", "go", "pi/one")
        for first in (0, 500):
            self.then_end("two", first)
            self.then(lambda: None)
            self.then(see)
        self.work()
        self.assertEqual(
            seen,
            [
                ([(0, False), (500, True), (500, False)], 1),
                ([(0, False), (500, False)], 2),
            ],
        )

    def test_a_box_that_went_on_while_an_order_was_copied_keeps_its_place(self):
        self.places, seen, true_take = 2, [], maker.take
        self.put(self.pi, "one", pictures=10)
        self.put(self.zero, "two", pictures=10)
        self.then_say("order", "pause", "pi/one")

        def take(*words):
            self.good("order", "go", "pi/one")
            self.station.look()
            self.station.works.round(0)
            true_take(*words)

        def come():
            self.put(self.pi, "three", pictures=10)
            self.station.look()
            self.patch(maker, "take", take)

        self.then(come)
        self.then(lambda: seen.append(self.working()))
        self.then_still(seen)
        self.work()
        self.assertEqual([each[0] for each in seen[0]], ["one", "two"])
        self.assertEqual(seen[1], (set(), {"one", "two"}))
        self.assertEqual(self.status(self.pi, "three")["state"], "done")

    def test_a_box_that_goes_on_alone_needs_no_room_beside_others(self):
        self.places, seen = 1, []
        self.put(self.pi, "one", pictures=10)
        self.then_say("order", "pause", "pi/one")
        self.then(lambda: setattr(self, "places", 0))
        self.then_still(seen)
        self.then_say("order", "go", "pi/one")
        self.then(lambda: None)
        self.then_still(seen)
        self.work()
        self.assertEqual(seen, [({"one"}, set()), (set(), {"one"})])

    def fill_the_disk(self):
        self.busy, self.missing = "the disk is full", 50
        for name, size in (("small", 10), ("large", 100)):
            note = self.station.book.notes["zero", name]
            note.mark, note.size = "copied", size

    def pass_minutes(self):
        self.later += self.settings.fault_seconds + 1

    def test_a_paused_order_does_not_let_a_full_disk_keep_the_others(self):
        self.places, seen = 1, []
        self.put(self.pi, "one", pictures=10)
        for name in ("small", "large"):
            self.put(self.zero, name, pictures=10)
        self.then(self.fill_the_disk)
        self.then_say("order", "pause", "pi/one")
        self.then(self.pass_minutes)
        self.turns(1)
        seen = [self.status(self.zero, name)["state"] for name in ("small", "large")]
        self.assertEqual(seen, ["waiting", "failed"])

    def test_no_order_goes_from_a_full_disk_for_one_that_is_paused(self):
        for name in ("small", "large"):
            self.put(self.zero, name, pictures=10)
        self.station.look()
        self.good("order", "pause", "zero/small")
        self.fill_the_disk()
        self.turns(1)
        self.pass_minutes()
        self.turns(1)
        self.assertEqual(self.status(self.zero, "large")["state"], "waiting")

    def test_no_order_goes_from_a_full_disk_for_one_that_was_cancelled(self):
        for name in ("small", "large"):
            self.put(self.zero, name, pictures=10)
        self.station.look()
        self.good("order", "cancel", "zero/small")
        self.fill_the_disk()
        true_reply = self.station.answers.reply

        def reply(sender, note, *words):
            if note.order != "small":
                true_reply(sender, note, *words)

        with mock.patch.object(self.station.answers, "reply", reply):
            self.turns(1)
            self.pass_minutes()
            self.turns(1)
        self.assertEqual(self.status(self.zero, "large")["state"], "waiting")

    def test_an_order_that_is_paused_in_the_line_does_not_begin(self):
        self.put(self.pi, "one", pictures=10)
        self.put(self.zero, "two", pictures=10)
        self.station.look()
        self.good("order", "pause", "pi/one")
        self.work()
        self.assertEqual(self.worked(), ["two"])
        self.assertEqual(self.status(self.pi, "one")["sentence"], HELD)
        self.good("order", "go", "pi/one")
        self.work()
        self.assertEqual(self.worked(), ["two", "one"])

    def test_an_order_that_is_paused_while_it_is_copied_begins_no_box(self):
        self.put(self.pi, "one", pictures=10)
        true_take = maker.take

        def take(*words):
            self.good("order", "pause", "pi/one")
            self.station.look()
            true_take(*words)

        with mock.patch.object(maker, "take", take):
            self.work()
        self.station.look()
        self.assertEqual(self.boxes, [])
        self.assertEqual(self.status(self.pi, "one")["sentence"], HELD)
        self.good("order", "go", "pi/one")
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def test_a_cancelled_order_begins_no_box_when_the_sender_cannot_be_told(self):
        self.put(self.pi, "one", pictures=10)
        self.station.look()
        self.good("order", "cancel", "pi/one")
        with mock.patch.object(self.station.answers, "reply"):
            self.turns(2)
        self.assertEqual(self.boxes, [])
        self.work()
        self.assertEqual(self.status(self.pi, "one")["sentence"], BY_OWNER)

    def test_the_owner_cancels_one_order_that_waits_and_one_that_works(self):
        self.places = 1
        for sender, name in ((self.pi, "one"), (self.zero, "two"), (self.pi, "three")):
            self.put(sender, name, pictures=10)
        self.then(lambda: self.assertEqual(self.worked(), ["one"]))
        self.then_say("order", "cancel", "pi/one")
        self.then_say("order", "cancel", "zero/two")
        self.work()
        self.assertEqual(
            [
                (
                    self.status(sender, name)["state"],
                    self.status(sender, name)["sentence"],
                )
                for sender, name in (
                    (self.pi, "one"),
                    (self.zero, "two"),
                    (self.pi, "three"),
                )
            ],
            [("cancelled", BY_OWNER), ("cancelled", BY_OWNER), ("done", "")],
        )

    def test_a_sender_that_cancels_reads_another_sentence(self):
        folder = self.put(self.pi, "one", pictures=10)

        def cancel():
            (folder / "CANCEL").touch()
            self.station.look()

        self.then(cancel)
        self.work()
        self.assertEqual(self.status(self.pi, "one")["sentence"], CANCELLED)

    def test_the_order_that_was_moved_last_is_the_next_one(self):
        self.places = 1
        for name in ("a", "b", "c", "d"):
            self.put(self.pi, name, pictures=10)
        self.put(self.zero, "z", pictures=10)
        self.station.look()
        self.good("order", "move", "pi/c")
        self.later += 1
        self.good("order", "move", "pi/d")
        self.station.look()
        waiting = self.good("state")["waiting"]
        self.assertEqual([each["order"] for each in waiting][:2], ["d", "c"])
        self.assertEqual([each["place"] for each in waiting], [1, 2, 3, 4, 5])
        self.work()
        self.assertEqual(self.worked(), ["d", "c", "z", "a", "b"])

    def test_a_later_order_of_the_same_name_does_not_inherit_the_wish(self):
        self.put(self.pi, "one", pictures=10)
        self.station.look()
        self.good("order", "cancel", "pi/one")
        self.work()
        for place in ("orders", "results"):
            with self.subTest(place):
                self.remove(self.pi.folder / place / "one")
        self.station.answers.forget(self.station.book.notes["pi", "one"])
        self.put(self.pi, "one", pictures=10)
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def remove(self, folder):
        for each in folder.iterdir():
            each.unlink()
        folder.rmdir()

    def test_each_action_is_written_down(self):
        self.put(self.pi, "one", pictures=10)
        self.station.look()
        for what in ("pause", "pause", "go", "cancel"):
            self.good("order", what, "pi/one", "--by", "Ada", "--signature", "7")
        self.assertEqual(
            [(each["order"], each["action"], each["signature"]) for each in self.log()],
            [("pi/one", what, "7") for what in ("pause", "go", "cancel")],
        )


class TestSettings(SteeredCase):
    def test_a_change_counts_for_running_boxes_without_a_restart(self):
        self.places, seen = 1, []
        self.put(self.pi, "one", pictures=1000)
        self.then_still(seen)
        self.then_say("set", "rest.pause", "yes")
        self.then(lambda: None)
        self.then_still(seen)
        self.then_state(seen)
        self.then_say("set", "rest.pause", "no")
        self.then(lambda: None)
        self.then_still(seen)
        self.work()
        self.assertEqual(
            [seen[0], seen[1], seen[3]],
            [(set(), {"one"}), ({"one"}, set()), (set(), {"one"})],
        )
        self.assertEqual(
            (seen[2]["pause"], seen[2]["stands_still_because"]), (True, PAUSED)
        )
        self.assertEqual(self.status(self.pi, "one")["state"], "done")


class TestState(SteeredCase):
    def test_the_guide_for_the_hub_names_every_field_of_a_state(self):
        guide = (FILES.parents[2] / "docs/steering.md").read_text("utf-8")
        shown = json.loads(re.search(r"```json\n(.*?)```", guide, re.DOTALL)[1])
        self.places, seen = 1, []
        self.put(self.pi, "one", pictures=1000)
        self.put(self.zero, "two", pictures=10)
        self.then_state(seen)
        self.work()
        self.assertEqual(shown.keys(), seen[0].keys())
        for part in ("running", "waiting"):
            self.assertEqual(shown[part][0].keys(), seen[0][part][0].keys())

    def test_it_shows_each_order_with_its_progress_and_its_end(self):
        self.places, seen = 2, []
        self.put(self.pi, "one", pictures=2000)
        self.put(self.pi, "two", pictures=10)
        self.then_state(seen)

        def later():
            self.clock += 99
            for first in (0, 500):
                self.find("one", first).parcel.percent = 50

        self.then(later)
        self.then_state(seen)
        self.work()
        early, late = (each["running"][0] for each in seen)
        self.assertEqual(
            {
                name: early[name]
                for name in (
                    "sender",
                    "order",
                    "kind",
                    "state",
                    "percent",
                    "boxes",
                    "graphics_card",
                )
            },
            {
                "sender": "pi",
                "order": "one",
                "kind": "film",
                "state": "running",
                "percent": 0,
                "boxes": 2,
                "graphics_card": False,
            },
        )
        self.assertIsNone(early["expected_end"])
        self.assertEqual(late["percent"], 25)
        left = datetime.fromisoformat(late["expected_end"]) - datetime.now(UTC)
        self.assertAlmostEqual(left.total_seconds(), 300, delta=15)
        waiting = seen[1]["waiting"][0]
        self.assertEqual(
            (
                waiting["order"],
                waiting["kind"],
                waiting["place"],
                waiting["expected_end"],
            ),
            ("two", "film", 1, None),
        )
        self.assertEqual(seen[1]["no_box_begins_because"], "all places are taken")
        self.assertLess(seen[1]["seconds_old"], 60)

    def test_the_card_is_asked_only_while_boxes_work(self):
        self.put(self.pi, "one", pictures=10)
        seen = []
        self.station.look()
        seen.append(self.good("state"))
        self.then_state(seen)
        self.work()
        self.assertEqual(
            [each["computer"]["graphics_card"] for each in seen], [False, True]
        )

    def test_a_state_that_cannot_be_written_does_not_stop_the_work(self):
        (self.settings.work / "state.json").mkdir()
        self.put(self.pi, "one", pictures=10)
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")


if __name__ == "__main__":
    main()

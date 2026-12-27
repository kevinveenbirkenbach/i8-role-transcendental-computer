import errno
import os
import stat
from contextlib import nullcontext
from functools import partial
from unittest import main, mock

from transcendental_computer.machine import maker
from transcendental_computer.machine.box import Interrupted
from transcendental_computer.orders import safe

from ._case import StationCase


class TestFaults(StationCase):
    def setUp(self):
        super().setUp()
        self.pi = self.sender("pi")

    def rest(self):
        self.later += self.settings.fault_seconds + 1

    def state(self, name):
        return self.status(self.pi, name)["state"]

    def test_an_interrupted_box_costs_neither_the_pieces_nor_the_card(self):
        self.put(self.pi, "one")
        self.card, cards = True, []
        faults = {500: Interrupted("docker was restarted")}
        good = self.box

        def box(box, task, *more):
            cards.append(box.card)
            if fault := faults.pop(task.words[1] if task.words[1:] else None, None):
                raise fault
            good(box, task, *more)

        self.box = box
        self.turns(1)
        self.station.look()
        self.assertEqual(self.state("one"), "waiting")
        self.rest()
        self.work()
        self.assertEqual(self.state("one"), "done")
        self.assertEqual([words[1:3] for words in self.boxes].count(("piece", 0)), 1)
        self.assertEqual(cards, [True] * 5)

    def test_a_fault_while_a_complete_order_is_copied_does_not_keep_an_old_gap(self):
        page = self.put(self.pi, "one") / "index.html"
        page.unlink()
        self.turns(1)
        page.write_text("page", encoding="utf-8")
        self.later += 2
        true_take, faults = maker.take, [OSError(28, "No space left on device")]

        def take(*words):
            if faults:
                raise faults.pop()
            true_take(*words)

        self.patch(maker, "take", take)
        self.turns(1)
        self.assertEqual(faults, [])
        self.rest()
        self.work()
        self.assertEqual(self.state("one"), "done")


class TestPowerCut(StationCase):
    def test_a_name_is_on_the_disk_before_the_program_goes_on(self):
        true_sync, synced = os.fsync, []

        def sync(number):
            true_sync(number)
            if stat.S_ISDIR(os.fstat(number).st_mode):
                synced.append(set(os.listdir(number)))

        self.patch(safe.os, "fsync", sync)
        with safe.Folder.at(self.home) as home, home.make("one") as folder:
            self.assertIn("one", synced[-1])
            folder.write("DONE", [b""])
            self.assertEqual(synced[-1], {"DONE"})

    def test_a_disk_that_cannot_sync_a_folder_is_still_used(self):
        true_sync = os.fsync

        def sync(number, place):
            if stat.S_ISDIR(os.fstat(place).st_mode):
                raise OSError(number, "no")
            true_sync(place)

        for number, stays in ((errno.EINVAL, False), (errno.EIO, True)):
            with (
                self.subTest(number),
                mock.patch.object(safe.os, "fsync", partial(sync, number)),
                safe.Folder.at(self.home) as home,
                self.assertRaises(OSError) if stays else nullcontext(),
            ):
                home.write("one", [b"data"])
        self.assertEqual((self.home / "one").read_text(encoding="utf-8"), "data")


class TestRoom(StationCase):
    def setUp(self):
        super().setUp()
        self.pi = self.sender("pi")
        self.busy = "the disk is full"
        for name, made in (("small", 10), ("large", 1000)):
            self.put(self.pi, name)
            self.station.look()
            note = self.station.book.notes["pi", name]
            note.mark, note.made = "copied", made

    def endings(self):
        return [
            self.station.book.notes["pi", name].state for name in ("small", "large")
        ]

    def test_the_order_that_holds_most_goes_when_the_disk_stays_full(self):
        self.missing = 1000
        self.turns(1)
        self.assertEqual(self.endings(), ["waiting", "waiting"])
        self.later += self.settings.fault_seconds + 1
        self.turns(1)
        self.assertEqual(self.endings(), ["waiting", "failed"])
        self.assertIn("disk", self.status(self.pi, "large")["sentence"])
        self.missing, self.busy = 0, ""
        self.work()
        self.assertEqual(self.endings(), ["done", "failed"])

    def test_after_one_order_went_the_next_one_gets_the_same_patience(self):
        self.put(self.pi, "third")
        self.missing = 10
        self.turns(1)
        self.later += self.settings.fault_seconds + 1
        self.turns(1)
        self.turns(1)
        self.assertEqual(self.endings(), ["waiting", "failed"])
        self.later += self.settings.fault_seconds + 1
        self.turns(1)
        self.assertEqual(self.endings(), ["failed", "failed"])

    def test_an_order_that_waits_alone_stays(self):
        self.station.leave(self.station.book.notes["pi", "small"])
        note = self.station.book.notes["pi", "large"]
        self.missing = 10
        room = self.station.room
        self.assertEqual(room.blockers([note], [note]), [])
        self.later += self.settings.fault_seconds + 1
        self.assertEqual(room.blockers([note], [note]), [])

    def test_no_order_goes_for_one_that_could_not_begin(self):
        self.station.book.notes["pi", "small"].aside_until = 10**12
        self.missing = 10
        self.turns(1)
        self.later += self.settings.fault_seconds + 1
        self.turns(1)
        self.assertEqual(self.endings(), ["waiting", "waiting"])

    def test_the_next_order_goes_when_the_largest_cannot_be_answered(self):
        true_give = self.station.answers.give

        def give(sender, note, *more):
            if note.order == "large":
                raise OSError("the folder is away")
            true_give(sender, note, *more)

        self.patch(self.station.answers, "give", give)
        self.missing = 10
        self.turns(1)
        self.later += self.settings.fault_seconds + 1
        self.turns(1)
        self.assertEqual(self.endings(), ["failed", "waiting"])

    def test_no_order_goes_when_that_would_not_free_enough(self):
        self.missing = 10**9
        self.turns(1)
        self.later += self.settings.fault_seconds + 1
        self.turns(1)
        self.assertEqual(self.endings(), ["waiting", "waiting"])

    def test_a_short_shortage_does_not_count_for_the_next_one(self):
        for self.missing in (1000, 0, 1000):
            self.later += self.settings.fault_seconds + 1
            self.busy = "the disk is full"
            self.turns(1)
        self.assertEqual(self.endings(), ["waiting", "waiting"])


if __name__ == "__main__":
    main()

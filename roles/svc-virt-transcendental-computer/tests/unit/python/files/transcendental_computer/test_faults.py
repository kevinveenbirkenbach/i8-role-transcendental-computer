import contextlib
import dataclasses
import errno
import os
import stat
from functools import partial
from itertools import count
from unittest import main, mock

from transcendental_computer.machine import maker
from transcendental_computer.machine.box import (
    BadOutput,
    ComputerFault,
    Interrupted,
    Killed,
    OrderFailed,
    OutOfTime,
)
from transcendental_computer.orders import safe, wish
from transcendental_computer.orders.note import Book
from transcendental_computer.senders import ORDERS

from ._case import MINUTE, StationCase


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

    def test_the_sender_hears_how_much_of_the_time_interruptions_took(self):
        film = self.kinds["film"]
        self.kinds["film"] = dataclasses.replace(
            film, limits=film.limits | {"minutes": 60}
        )
        self.start()
        true_time, late = maker.time.monotonic, [0]
        self.patch(maker.time, "monotonic", lambda: true_time() + late[0])
        runs = [(45, Interrupted("docker was restarted"))]
        runs.append((16, OutOfTime("the work was not done in the time it has")))

        def box(*_):
            spent, fault = runs.pop(0)
            late[0] += spent * MINUTE
            raise fault

        self.box = box
        self.put(self.pi, "one")
        self.turns(1)
        self.station.look()
        lost = "interruptions took 45 minutes of its time"
        self.assertIn(lost, self.status(self.pi, "one")["sentence"])
        self.rest()
        self.work()
        self.assertEqual((self.state("one"), runs), ("failed", []))
        self.assertIn(lost, self.status(self.pi, "one")["sentence"])
        report = self.report(self.pi, "one")
        self.assertEqual(report["seconds_lost_to_interruptions"] // MINUTE, 45)

    def test_a_waiting_order_names_the_time_a_stop_of_the_service_took(self):
        self.put(self.pi, "one")
        self.box = mock.Mock(side_effect=SystemExit)
        for minutes, told in ((1, "took 1 minute of"), (3, "took 4 minutes of")):
            with (
                mock.patch.object(
                    maker.time, "monotonic", side_effect=count(0, minutes * MINUTE)
                ),
                self.assertRaises(SystemExit),
            ):
                self.station.turn()
            self.start()
            self.station.look()
            self.assertIn(told, self.status(self.pi, "one")["sentence"])

    def test_without_an_interruption_the_time_has_no_other_reason(self):
        late = "the work was not done in the time it has"
        self.box = mock.Mock(side_effect=OutOfTime(late))
        self.put(self.pi, "one")
        self.work()
        self.assertEqual(self.status(self.pi, "one")["sentence"], late)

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

    def test_an_answer_that_cannot_be_given_now_is_given_later(self):
        self.put(self.pi, "one")
        self.box = mock.Mock(side_effect=OrderFailed("the page is broken"))
        true_give = self.station.answers.give
        faults = [OSError(errno.EIO, "Input/output error")]

        def give(*words):
            if faults:
                raise faults.pop()
            true_give(*words)

        self.patch(self.station.answers, "give", give)
        self.turns(1)
        self.station.look()
        self.assertEqual(self.state("one"), "waiting")
        self.rest()
        self.work()
        self.assertEqual(self.state("one"), "failed")

    def left_behind(self):
        return [
            path.name
            for path in self.settings.work.rglob("*")
            if "draft" in str(path.relative_to(self.settings.work)) and path.is_file()
        ]

    def test_a_box_that_was_interrupted_leaves_nothing_on_the_disk(self):
        self.put(self.pi, "one")
        seen = []

        def box(_box, _task, parcel, _ready):
            with contextlib.suppress(BadOutput):
                parcel.feed(b"piece.h264 9\nhalf")
            parcel.close()
            seen.extend(self.left_behind())
            raise Interrupted("docker was restarted")

        self.box = box
        self.turns(1)
        self.assertEqual(seen, ["piece.h264"])
        self.assertEqual(self.left_behind(), [])

    def test_a_copy_that_breaks_off_leaves_nothing_on_the_disk(self):
        self.put(self.pi, "one")
        seen = []

        def take(_order, _found, draft, _pulse):
            (draft / "half").write_bytes(b"half")
            seen.extend(self.left_behind())
            raise OSError(28, "No space left on device")

        self.patch(maker, "take", take)
        self.turns(1)
        self.assertEqual(seen, ["half"])
        self.assertEqual(self.left_behind(), [])

    def test_the_start_clears_what_a_crash_left_behind(self):
        self.put(self.pi, "one")
        self.station.look()
        for place in ("draft", "drafts/000000000"):
            folder = self.settings.work / "pi/one" / place
            folder.mkdir(parents=True)
            (folder / "half").write_bytes(b"half")
        self.assertEqual(len(self.left_behind()), 2)
        Book(self.settings.work, resume=False)
        self.assertEqual(len(self.left_behind()), 2)
        self.start()
        self.assertEqual(self.left_behind(), [])
        self.work()
        self.assertEqual(self.state("one"), "done")

    def test_a_film_that_is_ended_from_outside_is_tried_again_and_again(self):
        self.put(self.pi, "one")
        good = self.box
        self.box = mock.Mock(side_effect=Killed("something else ended the box"))
        for _ in range(maker.MOST_FALLS + 1):
            self.turns(1)
            self.rest()
        self.assertEqual(self.box.call_count, maker.MOST_FALLS + 1)
        self.box = good
        self.work()
        self.assertEqual(self.state("one"), "done")

    def test_a_damaged_wish_of_one_order_stops_neither_the_start_nor_others(self):
        for name in ("one", "two", "three"):
            self.put(self.pi, name)
        self.station.look()
        for name, text in (("one", "{"), ("two", "[]")):
            path = self.settings.work / "pi" / name / wish.FILE
            path.write_text(text, encoding="utf-8")
        wish.write(self.settings.work / "pi/three", wish.Wish(cancel=True))
        self.start()
        self.work()
        self.assertEqual(
            [self.state(name) for name in ("one", "two", "three")],
            ["done", "done", "cancelled"],
        )


class PowerCut(BaseException):
    pass


class TestFalls(StationCase):
    def setUp(self):
        super().setUp()
        self.pi = self.sender("pi")
        self.put(self.pi, "one")
        self.note = self.settings.work / "pi/one/note.json"
        self.cards, self.disk, self.held, true_sync = [], b"", b"", os.fsync

        def sync(number):
            true_sync(number)
            if self.note.exists() and os.path.samestat(
                os.fstat(number), self.note.parent.stat()
            ):
                self.disk = self.note.read_bytes()

        self.patch(safe.os, "fsync", sync)

    def end(self, piece, fault):
        """
        Args:
            piece: number of the first picture at which the run ends.
            fault: how it ends.
        """
        good = self.box

        def box(box, task, *more):
            self.cards.append(box.card)
            if task.words[1:2] == (piece,):
                self.held = self.disk
                raise fault
            good(box, task, *more)

        with mock.patch.object(self, "box", box):
            self.station.turn()
        self.later += self.settings.fault_seconds + 1

    def fall(self, piece):
        """
        Args:
            piece: number of the first picture at which the computer goes down; the disk keeps what was synced by then.
        """
        with self.assertRaises(PowerCut):
            self.end(piece, PowerCut())
        self.note.write_bytes(self.held)
        self.start()
        self.later += self.settings.fault_seconds + 1

    def test_an_order_that_always_brings_the_computer_down_ends(self):
        for _ in range(maker.MOST_FALLS):
            self.fall(0)
        self.work()
        status = self.status(self.pi, "one")
        self.assertEqual(status["state"], "failed")
        self.assertIn("went down 3 times in a row", status["sentence"])

    def test_a_finished_piece_between_two_falls_makes_them_count_anew(self):
        for piece in (0, 0, 500, 500, 1000, 1000):
            self.fall(piece)
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def test_a_card_that_brings_the_computer_down_gives_the_work_to_the_processor(self):
        self.card = True
        for _ in range(maker.MOST_FALLS):
            self.fall(0)
        self.assertEqual(set(self.cards), {True})
        self.end(500, ComputerFault("no answer"))
        self.end(1000, Interrupted("docker was restarted"))
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")
        self.assertEqual(set(self.cards[maker.MOST_FALLS :]), {False})
        report = (self.answer(self.pi, "one") / "report.json").read_text("utf-8")
        self.assertIn("went down 3 times in a row", report)

    def test_a_card_that_is_gone_after_the_falls_leaves_all_tries_to_the_processor(
        self,
    ):
        self.card = True
        for _ in range(maker.MOST_FALLS):
            self.fall(0)
        self.card = False
        for _ in range(maker.MOST_FALLS - 1):
            self.fall(0)
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def test_a_run_that_ends_without_a_piece_leaves_the_falls_before_it(self):
        for fault in (Interrupted("docker was restarted"), ComputerFault("no answer")):
            self.fall(0)
            self.end(0, fault)
        self.fall(0)
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "failed")

    def stopped_after_a_fall(self):
        """Returns: a patch that stops the program as soon as a fall is written down."""
        book = self.station.book
        true_keep = book.keep

        def keep(note):
            true_keep(note)
            if note.falls:
                raise SystemExit

        return mock.patch.object(book, "keep", keep)

    def test_a_stop_right_before_a_run_is_no_fall(self):
        for _ in range(maker.MOST_FALLS):
            with self.stopped_after_a_fall(), self.assertRaises(SystemExit):
                self.station.turn()
            self.start()
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def test_a_changed_order_does_not_answer_for_the_falls_of_the_old_one(self):
        for _ in range(maker.MOST_FALLS):
            self.fall(0)
        sums = self.pi.folder / ORDERS / "one/SHA256SUMS"
        sums.write_text(sums.read_text("utf-8").replace("  index", " *index"), "utf-8")
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")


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
                self.assertRaises(OSError) if stays else contextlib.nullcontext(),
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
        self.station.entrance.leave(self.station.book.notes["pi", "small"])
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

import dataclasses
import os
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, mock

from transcendental_computer.machine import box
from transcendental_computer.machine.box import Box, Log, OrderFailed, Parcel, Task
from transcendental_computer.machine.work import Run, Work
from transcendental_computer.machine.works import Works, share
from transcendental_computer.orders.kind import read_all
from transcendental_computer.orders.note import Note
from transcendental_computer.orders.order import Cancelled
from transcendental_computer.settings import load

from .._case import FILES

STAND_IN = Path(__file__).parent / "stand_in"


class TestShare(TestCase):
    def test_the_free_cores_are_used_and_never_more_than_there_are(self):
        for cores, most, wanted, given in (
            (8, 1024, {"a": [8]}, {"a": [8]}),
            (8, 1024, {"a": [8, 8]}, {"a": [4, 4]}),
            (8, 1024, {"a": [8], "b": [1]}, {"a": [7], "b": [1]}),
            (8, 1024, {"a": [8, 8, 8], "b": [8]}, {"a": [2, 2, 2], "b": [2]}),
            (16, 4, {"a": [8, 8]}, {"a": [2, 2]}),
            (16, 4, {"a": [8, 8], "b": [8]}, {"a": [2, 2], "b": [4]}),
            (1, 1024, {"a": [8, 8, 8]}, {"a": [0.33, 0.33, 0.33]}),
            (8, 1024, {}, {}),
        ):
            with self.subTest(cores=cores, most=most, wanted=wanted):
                self.assertEqual(share(cores, most, wanted), given)


class TestClients(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home, self.hot, self.pipes = Path(place.name), False, {}
        surroundings = {
            "PATH": f"{STAND_IN}:{os.environ['PATH']}",
            "STAND_IN": str(self.home),
        }
        patch = mock.patch.dict(os.environ, surroundings)
        patch.start()
        self.addCleanup(patch.stop)
        self.settings = dataclasses.replace(load(FILES), folder=self.home)
        self.computer = SimpleNamespace(
            settings=self.settings,
            stands_still=lambda: "too hot" if self.hot else "",
            cores=lambda: 6,
        )
        self.film = read_all(FILES / "kinds")["film"]
        self.works = Works(self.computer)
        self.addCleanup(self.works.ready.close)
        self.one, self.two = self.order("one"), self.order("two")

    def order(self, name):
        note = Note.new("pi", name, time.time(), 0)
        work = Work(None, note, self.home / name)
        work.kind = self.film
        self.works.open(work)
        folder = self.home / name
        folder.mkdir()
        parcel = Parcel(folder, lambda each: each == "piece.h264", 10**9, 1)
        log = Log(folder / "log.txt", 1000)
        one = Box(self.film, False, log, self.computer)
        os.mkfifo(self.home / one.name)
        run = Run(one, parcel, ("make",), None, folder, False, time.monotonic())
        work.runs.append(run)
        one.run(Task({}, ("make",), 600), parcel, self.works.ready)
        run.started = True
        self.pipes[name] = (self.home / one.name).open("wb", buffering=0)
        self.addCleanup(self.pipes[name].close)
        self.addCleanup(one.let_go)
        return one

    def calls(self, word):
        """
        Args:
            word: for docker, the first one.

        Returns:
            What docker was told with it, without this word.
        """
        lines = (self.home / "calls").read_text("utf-8").splitlines()
        return [line.split()[1:] for line in lines if line.split()[0] == word]

    def end(self, one, name):
        self.pipes[name].close()
        while not one.over:
            self.works.round(5)
        one.finish(None)

    def test_each_box_is_heard_while_the_other_one_works(self):
        for part in (b"piece.h264 6\n", b"abc", b"def"):
            self.pipes["one"].write(part)
            self.works.round(5)
        self.pipes["two"].write(b"piece.h264 2\n12")
        self.end(self.one, "one")
        self.assertFalse(self.two.over)
        self.end(self.two, "two")
        self.assertEqual(
            [(self.home / name / "piece.h264").read_bytes() for name in ("one", "two")],
            [b"abcdef", b"12"],
        )

    def test_a_box_that_ends_early_is_the_only_one_that_is_killed(self):
        self.one.stop(Cancelled())
        self.works.round(0)
        self.assertEqual(self.calls("kill"), [["--signal=TERM", self.one.name]])
        self.pipes["two"].write(b"piece.h264 2\n12")
        with self.assertRaises(Cancelled):
            self.end(self.one, "one")
        self.end(self.two, "two")

    def test_a_box_that_says_nonsense_is_the_only_one_that_fails(self):
        self.pipes["one"].write(b"DONE 0\n")
        self.pipes["two"].write(b"piece.h264 2\n12")
        with self.assertRaisesRegex(OrderFailed, "none of its results"):
            self.end(self.one, "one")
        self.end(self.two, "two")

    def test_a_fault_of_docker_with_one_box_leaves_the_other_alone(self):
        with mock.patch.object(self.one, "tend", side_effect=box.ComputerFault("no")):
            self.works.round(0)
        self.assertTrue(self.one.over)
        with self.assertRaises(box.ComputerFault):
            self.one.finish(None)
        self.pipes["two"].write(b"piece.h264 2\n12")
        self.end(self.two, "two")

    def test_all_boxes_stand_still_while_the_processor_is_too_hot(self):
        self.hot = True
        self.works.round(0)
        self.works.round(0)
        names = [[self.one.name], [self.two.name]]
        self.assertEqual(self.calls("pause"), names)
        self.hot = False
        self.works.round(0)
        self.assertEqual(self.calls("unpause"), names)

    def test_a_box_that_works_gets_more_cores_when_another_one_ends(self):
        self.works.round(0)
        self.pipes["one"].write(b"piece.h264 2\n12")
        self.end(self.one, "one")
        self.works.round(0)
        self.assertEqual(
            self.calls("update"),
            [
                ["--cpus=3.0", self.one.name],
                ["--cpus=3.0", self.two.name],
                ["--cpus=4.0", self.two.name],
            ],
        )
        self.computer.settings = dataclasses.replace(self.settings, order_cores=2)
        self.works.round(0)
        self.assertEqual(self.calls("update")[-1], ["--cpus=2.0", self.two.name])

    def test_what_a_box_has_already_does_not_count_as_still_to_take(self):
        limit = self.film.limits["memory_gigabytes"] * 2**30
        other = Note.new("zero", "three", time.time(), 0)
        self.assertEqual(self.works.kept(other, 5).memory, 2 * limit)
        for place in ("system.slice/docker-7.scope", "docker/7"):
            groups = self.home / "groups" / place.replace("/", "-")
            (groups / place).mkdir(parents=True)
            (groups / place / "memory.stat").write_text(
                f"anon 1000\nfile {limit}\nshmem 24\nanon_thp 9\n", encoding="utf-8"
            )
            with self.subTest(place), mock.patch.object(box, "GROUPS", groups):
                kept = self.works.kept(other, 5)
                self.assertEqual((kept.own, kept.memory), (5, 2 * (limit - 1024)))
                self.assertEqual(self.one.wants(), limit - 1024)

    def test_a_box_that_was_not_made_does_not_count_the_memory_of_all_others(self):
        (self.home / "docker").mkdir()
        (self.home / "docker/memory.stat").write_text("anon 5000\n", encoding="utf-8")
        unmade = Box(self.film, False, None, self.computer)
        with mock.patch.object(box, "GROUPS", self.home):
            self.assertEqual(unmade.held(), 0)

    def test_the_box_that_joins_the_pieces_may_write_them_all_once_more(self):
        work = self.works.all["pi", "one"]
        most = self.film.limits["output_gigabytes"] * 10**9
        work.note.made = 9 * 10**9
        for words, left in ((("piece", 0, 500), most - 9 * 10**9), (("make",), most)):
            work.runs[0].words = words
            with self.subTest(words):
                self.assertEqual(work.unwritten(), left)

    def test_the_time_of_a_box_ends_when_the_box_ends(self):
        runs, true_time = self.works.runs, time.monotonic
        self.pipes["one"].write(b"piece.h264 2\n12")
        self.end(self.one, "one")
        with mock.patch.object(time, "monotonic", lambda: true_time() + 600):
            one, two = (run.seconds() for run in runs)
        self.assertLess(one, 300)
        self.assertGreater(two, 600)

    def test_a_box_with_half_of_its_cores_gets_twice_the_time(self):
        start = time.monotonic()
        self.computer.cores = lambda: 4
        with mock.patch.object(time, "monotonic", lambda: start):
            self.works.round(0)
        with mock.patch.object(time, "monotonic", lambda: start + 1000):
            self.works.round(0)
            self.assertIsNone(self.one.reason)
            for run in self.works.runs:
                self.assertAlmostEqual(run.seconds(), 500, delta=5)
            self.computer.cores = lambda: 8
            self.works.round(0)
        with mock.patch.object(time, "monotonic", lambda: start + 1090):
            self.works.round(0)
            self.assertIsNone(self.one.reason)
            self.assertAlmostEqual(self.works.runs[0].seconds(), 590, delta=5)
        with mock.patch.object(time, "monotonic", lambda: start + 1110):
            self.works.round(0)
        self.assertIsInstance(self.one.reason, box.OutOfTime)

    def test_a_stop_ends_all_boxes_with_one_word_to_docker(self):
        self.works.halt()
        self.assertEqual(self.calls("rm"), [["--force", self.one.name, self.two.name]])
        for each in (self.one, self.two):
            self.assertIn(f"--name={each.name}", sum(self.calls("create"), []))


if __name__ == "__main__":
    main()

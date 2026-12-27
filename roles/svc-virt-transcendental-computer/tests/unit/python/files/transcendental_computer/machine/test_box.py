import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, mock

from transcendental_computer.machine import box
from transcendental_computer.orders.kind import read_all
from transcendental_computer.settings import load

from .._case import FILES


class TestParcel(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder = Path(place.name)
        self.parcel = box.Parcel(self.folder, lambda name: name.endswith(".txt"), 10, 2)
        self.addCleanup(self.parcel.close)

    def test_files_come_out_whole_however_the_output_is_cut(self):
        for byte in b"a.txt 3\nabcprogress 40\nb.txt 2\nxya.txt 1\nd":
            self.parcel.feed(bytes([byte]))
        self.parcel.close()
        self.assertEqual(
            [(self.folder / name).read_bytes() for name in ("a.txt", "b.txt")],
            [b"abcd", b"xy"],
        )
        self.assertEqual((self.parcel.percent, self.parcel.whole()), (40, True))

    def test_what_is_no_result_is_refused(self):
        for data in (
            b"DONE 0\n",
            b"a.txt -1\n",
            b"a.txt\n",
            b"a.txt 11\n",
            b"x" * 300,
            b"a.txt 1\nxb.txt 1\nxc.txt 1\nx",
        ):
            with self.subTest(data[:10]), tempfile.TemporaryDirectory() as place:
                parcel = box.Parcel(
                    Path(place), lambda name: name.endswith(".txt"), 10, 2
                )
                with self.assertRaises(box.BadOutput):
                    parcel.feed(data)
                parcel.close()

    def test_a_file_that_ends_too_early_is_not_whole(self):
        self.parcel.feed(b"a.txt 3\nab")
        self.assertFalse(self.parcel.whole())


class TestLog(TestCase):
    def test_the_log_is_cut_and_its_last_line_is_kept(self):
        with tempfile.TemporaryDirectory() as place:
            log = box.Log(Path(place) / "log.txt", 100)
            for number in range(1000):
                log.add(f"line {number}\n".encode())
            self.assertEqual(log.path.stat().st_size, 100)
            self.assertEqual(log.last_line(), "line 999")
            log.add(b"a \x1b]0;b\x07 c\n\x1b\n")
            self.assertEqual(log.last_line(), "a ]0;b c")


class TestJudge(TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as place:
            self.log = box.Log(Path(place) / "log.txt", 0)
        computer = SimpleNamespace(settings=load(FILES), too_hot=bool)
        film = read_all(FILES / "kinds")["film"]
        self.box = box.Box(film, False, self.log, computer)

    def judge(self, **state):
        state = {
            "Status": "exited",
            "Error": "",
            "OOMKilled": False,
            "ExitCode": 0,
            "whole": True,
        } | state
        whole = state.pop("whole")
        answer = SimpleNamespace(returncode=0, stdout=json.dumps(state), stderr="")
        with mock.patch.object(box, "docker", return_value=answer):
            self.box.judge(SimpleNamespace(whole=lambda: whole))

    def test_who_is_to_blame(self):
        self.judge()
        for blamed, state in (
            (box.ComputerFault, {"Error": "no such device", "ExitCode": 128}),
            (box.ComputerFault, {"Status": "created"}),
            (box.Interrupted, {"Status": "running"}),
            (box.OrderFailed, {"OOMKilled": True, "ExitCode": 137}),
            (box.Interrupted, {"ExitCode": 137}),
            (box.Interrupted, {"ExitCode": 143}),
            (box.OrderFailed, {"ExitCode": 125}),
            (box.OrderFailed, {"whole": False}),
        ):
            with self.subTest(state), self.assertRaises(blamed):
                self.judge(**state)

    def test_without_docker_no_order_is_to_blame(self):
        with (
            mock.patch.dict("os.environ", {"PATH": "/nowhere"}),
            self.assertRaises(box.ComputerFault),
        ):
            box.docker("info")

    def test_the_rest_of_an_earlier_box_does_not_count_for_the_next(self):
        self.box.stood = 600
        answer = SimpleNamespace(returncode=1, stderr="no")
        with (
            mock.patch.object(box, "docker", return_value=answer),
            self.assertRaises(box.ComputerFault),
        ):
            self.box.run(box.Task({}, ("make",), 1), mock.Mock(), bool)
        self.assertEqual(self.box.stood, 0)


if __name__ == "__main__":
    main()

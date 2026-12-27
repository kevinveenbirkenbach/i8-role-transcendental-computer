import contextlib
import dataclasses
import io
import os
import resource
import socket
import tempfile
from pathlib import Path
from unittest import TestCase, main, mock

from transcendental_computer import door
from transcendental_computer.orders.safe import Folder
from transcendental_computer.senders import ORDERS, Sender
from transcendental_computer.settings import load

from ._case import FILES, deep_folder


class TestDoor(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = Path(place.name).resolve()
        self.sender = Sender(self.home.name, self.home / "pi", "tc-pi")
        self.orders = self.sender.folder / ORDERS
        self.orders.mkdir(parents=True)
        self.places = self.home / "places"
        self.places.mkdir()
        self.settings = dataclasses.replace(
            load(FILES),
            look_seconds=1,
            order_bytes=5000,
            sender_bytes=8000,
            sender_files=9,
        )
        self.addCleanup(os.umask, os.umask(0o022))

    def enter(self, *work):
        """
        Args:
            work: stands in for the program that takes the files.

        Returns:
            The exit code, the most bytes a file may have, and whether files can be brought.
        """
        sizes, calls, true_open = {}, [], door.subprocess.Popen

        def start(words, **more):
            calls.append(words)
            return true_open(work, **more)

        with (
            mock.patch.object(door, "PROGRAM", "sh"),
            mock.patch.object(door.os, "nice"),
            mock.patch.object(
                door.resource,
                "setrlimit",
                lambda what, size: sizes.update({what: size[0]}),
            ),
            mock.patch.object(door.subprocess, "Popen", start),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            code = door.enter(self.sender, self.places, self.settings)
        if not calls:
            return code, 0, False
        return code, sizes[resource.RLIMIT_FSIZE], "-ro" not in calls[0]

    def test_no_file_can_be_larger_than_an_order(self):
        self.assertEqual(self.enter("true"), (0, 5000, True))

    def test_a_full_sender_can_only_fetch(self):
        (self.orders / "large").write_bytes(b"x" * 8000)
        self.assertEqual(self.enter("true"), (0, 5000, False))

    def test_too_many_files_close_the_door_for_new_ones(self):
        for number in range(9):
            (self.orders / str(number)).touch()
        self.assertEqual(self.enter("true"), (0, 5000, False))

    def test_folders_too_deep_to_be_counted_close_the_door_too(self):
        settings = dataclasses.replace(self.settings, sender_files=5000)
        with mock.patch.object(self, "settings", settings):
            self.assertEqual(self.enter("true"), (0, 5000, True))
            deep_folder(self.orders, 1500)
            self.assertEqual(self.enter("true"), (0, 5000, False))
        with Folder.at(self.sender.folder) as place:
            place.remove(ORDERS)

    def test_a_sender_has_only_so_many_connections_at_once(self):
        places = [door.place_of(self.places, 4) for _ in range(5)]
        try:
            self.assertEqual([bool(each) for each in places], [True] * 4 + [False])
            self.assertEqual(self.enter("true"), (1, 0, False))
        finally:
            for each in places[:4]:
                each.close()
        self.assertEqual(self.enter("true")[0], 0)

    def test_another_program_cannot_take_the_places_by_their_names(self):
        with contextlib.ExitStack() as taken:
            for number in range(self.settings.sender_connections):
                place = taken.enter_context(socket.socket(socket.AF_UNIX))
                place.bind(f"\0transcendental-computer/{self.sender.name}/{number}")
            self.assertEqual(self.enter("true")[0], 0)

    def test_a_transfer_that_grows_too_large_is_ended(self):
        code, *_ = self.enter(
            "sh", "-c", f"head -c 9000 /dev/zero > {self.orders}/large; exec sleep 30"
        )
        self.assertEqual(code, 1)

    def test_a_full_sender_may_take_long_to_fetch(self):
        (self.orders / "large").write_bytes(b"x" * 9000)
        self.assertEqual(self.enter("sleep", "2")[0], 0)

    def test_a_folder_that_goes_away_while_it_is_counted_does_not_open_the_door(self):
        (self.orders / "going").mkdir()
        (self.orders / "large").write_bytes(b"x" * 8000)
        true_below = Folder.below

        def below(folder, name):
            if name == "going":
                raise FileNotFoundError
            return true_below(folder, name)

        with mock.patch.object(Folder, "below", below):
            self.assertEqual(self.enter("true"), (0, 5000, False))

    def test_a_full_sender_hears_which_orders_are_not_complete(self):
        for name in ("whole", "half"):
            (self.orders / name).mkdir()
        (self.orders / "whole/READY").touch()
        said = door.why_full(self.orders, self.settings)
        self.assertIn("half", said)
        self.assertNotIn("whole", said)


if __name__ == "__main__":
    main()

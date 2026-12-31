import dataclasses
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock

from transcendental_computer import first, station
from transcendental_computer.machine.box import BadOutput, Box, OrderFailed
from transcendental_computer.orders.kind import read_all
from transcendental_computer.orders.note import Book
from transcendental_computer.senders import ORDERS, RESULTS, Sender
from transcendental_computer.settings import load
from transcendental_computer.station import Station

FILES = Path(__file__).parents[5] / "files"
FILM = {
    "kind": "film",
    "page": "index.html",
    "first_picture": 1,
    "pictures": 1200,
    "pictures_per_second": 24,
    "width": 640,
    "height": 360,
}
MINUTE, DAY = 60, 86400


def deep_folder(home, levels):
    """
    Args:
        home: a folder.
        levels: how many folders are made in it, each one in the one before.
    """
    place = os.open(home, os.O_RDONLY)
    for _ in range(levels):
        os.mkdir("d", dir_fd=place)
        inner = os.open("d", os.O_RDONLY, dir_fd=place)
        os.close(place)
        place = inner
    os.close(place)


class StationCase(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = Path(place.name).resolve()
        self.settings = dataclasses.replace(
            load(FILES), folder=self.home / "state", look_seconds=1
        )
        self.settings.work.mkdir(parents=True)
        self.senders, self.later, self.busy, self.card = [], 0, "", False
        self.boxes, self.during, self.missing = [], lambda _words: None, 0
        self.places, self.parcel = 1, None
        self.kinds = read_all(FILES / "kinds")
        self.patch(Box, "run", lambda box, *words: self.box(box, *words))
        self.patch(Box, "finish", self.finish)
        self.patch(station, "clear", lambda: None)
        true_time = first.time.time
        self.patch(first.time, "time", lambda: true_time() + self.later)
        self.start()

    def patch(self, place, name, stand_in):
        patch = mock.patch.object(place, name, stand_in)
        patch.start()
        self.addCleanup(patch.stop)

    def start(self):
        book = Book(self.settings.work, resume=True)
        self.station = Station(self.computer(), lambda: self.senders, self.kinds, book)

    def computer(self):
        """
        Returns:
            Stands in for the real computer, as busy, with the card and with room for as many boxes as this test wants.
        """
        return SimpleNamespace(
            settings=self.settings,
            wait=lambda: self.busy,
            beside=lambda many, _: "" if many < self.places else "all places are taken",
            begun=lambda: None,
            cores=lambda: 8,
            disk_missing=lambda: self.missing,
            has_card=lambda: self.card,
            stands_still=str,
            refresh=lambda: None,
            use=lambda card: {"graphics_card": card},
        )

    @staticmethod
    def finish(_box, fault):
        """
        Args:
            fault: with which the box ended, or nothing.
        """
        if fault:
            raise fault

    def look_all_the_time(self):
        """Returns: nothing; from now on the station looks at the senders whenever it could."""
        true_pulse = self.station.pulse

        def pulse(work):
            self.station.next_look = 0
            return true_pulse(work)

        self.station.pulse = pulse

    def box(self, box, task, parcel, _ready):
        """
        Args:
            box: whose place this takes.
            task: what the real box would see and be told.
            parcel: gets what a real box would hand over.
        """
        words, self.parcel = task.words, parcel
        self.boxes.append((next(iter(task.mounts)).parent.name, *words))
        self.during(words)
        name = "piece.h264" if words[0] == "piece" else box.kind.results[0]
        try:
            parcel.feed(f"{name} 4\n".encode() + b"data")
        except BadOutput as error:
            raise OrderFailed(str(error)) from error
        finally:
            parcel.close()

    def sender(self, name):
        sender = Sender(name, self.home / name, "")
        for each in (ORDERS, RESULTS):
            (sender.folder / each).mkdir(parents=True)
        self.senders.append(sender)
        return sender

    def put(self, sender, name, paper=None, **changes):
        """
        Args:
            sender: who orders.
            name: of the order.
            paper: the values, those of a film without it.
            changes: values that differ.

        Returns:
            The folder of the order.
        """
        folder = sender.folder / ORDERS / name
        folder.mkdir()
        (folder / "index.html").write_text("page", encoding="utf-8")
        (folder / "order.json").write_text(
            json.dumps((paper or FILM) | changes), encoding="utf-8"
        )
        first.seal(folder)
        return folder

    def answer(self, sender, name):
        return sender.folder / RESULTS / name

    def status(self, sender, name):
        return json.loads(
            (self.answer(sender, name) / "status.json").read_text(encoding="utf-8")
        )

    def report(self, sender, name):
        return json.loads(
            (self.answer(sender, name) / "report.json").read_text(encoding="utf-8")
        )

    def names(self, sender, name):
        return {each.name for each in self.answer(sender, name).iterdir()}

    def work(self):
        self.turns(20)

    def turns(self, turns):
        for _ in range(turns):
            if not self.station.turn():
                return

    def worked(self):
        """Returns: the orders in the order they came into a box, each turn once."""
        turns = [name for name, *_ in self.boxes]
        return [
            name
            for number, name in enumerate(turns)
            if number == 0 or turns[number - 1] != name
        ]

import dataclasses
import json
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase

from transcendental_computer import first
from transcendental_computer.installer import with_own_image
from transcendental_computer.machine.box import NAME
from transcendental_computer.orders.kind import read_all
from transcendental_computer.orders.note import Book
from transcendental_computer.senders import ORDERS, RESULTS, Sender
from transcendental_computer.settings import load
from transcendental_computer.station import Station

FILES = Path(__file__).parents[5] / "files"
PROBE = Path(__file__).parent / "kinds"


def docker(*words):
    return subprocess.run(
        ["docker", *words], capture_output=True, text=True, check=False
    )


def boxes():
    return docker("ps", "--all", "--quiet", "--filter", f"label={NAME}").stdout.split()


class BoxCase(TestCase):
    kinds = FILES / "kinds"

    @classmethod
    def setUpClass(cls):
        cls.known = read_all(cls.kinds)
        for kind in with_own_image(cls.kinds):
            subprocess.run(
                [
                    "docker",
                    "build",
                    "--quiet",
                    "--tag",
                    kind.image,
                    str(cls.kinds / kind.name),
                ],
                check=True,
                capture_output=True,
            )

    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        home = Path(place.name).resolve()
        self.settings = dataclasses.replace(
            load(FILES), folder=home / "state", look_seconds=1, grace_seconds=3
        )
        self.settings.work.mkdir(parents=True)
        self.sender, self.card, self.hot = Sender("pi", home / "pi", ""), False, False
        self.places, self.cores = 1, 8
        for each in (ORDERS, RESULTS):
            (self.sender.folder / each).mkdir(parents=True)
        self.start()

    def start(self):
        book = Book(self.settings.work, resume=True)
        computer = SimpleNamespace(
            settings=self.settings,
            wait=str,
            beside=lambda many, _: "" if many < self.places else "all places are taken",
            begun=lambda: None,
            cores=lambda: self.cores,
            disk_missing=int,
            has_card=lambda: self.card,
            stands_still=lambda: "too hot" if self.hot else "",
            refresh=lambda: None,
            use=lambda card: {"graphics_card": card},
        )
        self.station = Station(computer, lambda: [self.sender], self.known, book)

    def put(self, name, paper):
        folder = self.sender.folder / ORDERS / name
        folder.mkdir()
        (folder / "order.json").write_text(json.dumps(paper), encoding="utf-8")
        first.seal(folder)
        return folder

    def answer(self, name):
        return self.sender.folder / RESULTS / name

    def status(self, name):
        return json.loads(
            (self.answer(name) / "status.json").read_text(encoding="utf-8")
        )

    def later(self, seconds, work):
        timer = threading.Timer(seconds, work)
        timer.start()
        self.addCleanup(timer.cancel)

    def timed_turn(self):
        start = time.monotonic()
        self.station.turn()
        return time.monotonic() - start

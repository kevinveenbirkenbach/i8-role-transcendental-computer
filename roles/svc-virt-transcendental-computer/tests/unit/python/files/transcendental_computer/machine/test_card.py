import json
import os
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, mock

from transcendental_computer.machine import card


class TestAnswer(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = Path(place.name)
        self.card = card.Card()
        for patch in (
            mock.patch.dict(os.environ, {"PATH": f"{self.home}:{os.environ['PATH']}"}),
            mock.patch.multiple(card, PATIENCE=0.3, REST=0),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def program(self, *lines):
        """
        Args:
            lines: of the program that stands in for the one of the card.
        """
        path = self.home / card.ASK[0]
        text = "\n".join(("#!/bin/sh", f"echo call >>{self.home}/calls", *lines))
        path.write_text(f"{text}\n", encoding="utf-8")
        path.chmod(0o755)

    def calls(self):
        return len((self.home / "calls").read_text("utf-8").splitlines())

    def test_the_card_says_how_busy_it_is(self):
        with mock.patch.object(card, "PATIENCE", 30):
            for lines, answer in (
                (["echo '5, 15000'"], (5, 15000)),
                (["echo '5, 15000'", "echo '7, 1'"], (5, 15000)),
                (["echo '[N/A], 15000'"], None),
                (["echo '5, 15000'", "exit 9"], None),
                ([], None),
            ):
                self.program(*lines)
                with self.subTest(lines):
                    self.assertEqual(self.card.answer(), answer)

    def test_without_its_program_there_is_no_card(self):
        with mock.patch.dict(os.environ, {"PATH": str(self.home)}):
            self.assertIsNone(self.card.answer())

    def test_a_card_that_hangs_is_waited_for_once(self):
        self.program("exec sleep 60")
        self.assertIsNone(self.card.answer())
        hangs, start = self.card.client, time.monotonic()
        self.addCleanup(hangs.kill)
        for _ in range(20):
            self.assertIsNone(self.card.answer())
        self.assertLess(time.monotonic() - start, 3)
        self.assertEqual(self.calls(), 1)
        self.program("echo '5, 15000'")
        hangs.kill()
        hangs.wait()
        with mock.patch.object(card, "PATIENCE", 30):
            self.assertEqual(self.card.answer(), (5, 15000))

    def test_a_card_that_always_answers_late_is_left_alone_for_a_while(self):
        self.program("sleep 0.6", "echo '5, 15000'")
        with mock.patch.object(card, "REST", 600):
            self.assertIsNone(self.card.answer())
        self.card.client.wait()
        for _ in range(5):
            self.assertIsNone(self.card.answer())
        self.assertEqual(self.calls(), 1)
        later = time.monotonic() + 601
        with (
            mock.patch.object(card, "PATIENCE", 30),
            mock.patch.object(card.time, "monotonic", lambda: later),
        ):
            self.assertEqual(self.card.answer(), (5, 15000))
        self.assertEqual(self.calls(), 2)


class TestCard(TestCase):
    def test_a_card_counts_only_when_docker_can_hand_it_on(self):
        for there, said, usable in (
            ((1, 2), {"Runtimes": {"runc": {}, "nvidia": {}}}, True),
            ((1, 2), {"DiscoveredDevices": [{"ID": "nvidia.com/gpu=0"}]}, True),
            ((1, 2), {"Runtimes": {"runc": {}}, "DiscoveredDevices": None}, False),
            (None, {"Runtimes": {"nvidia": {}}}, False),
        ):
            answer = SimpleNamespace(returncode=0, stdout=json.dumps(said))
            with (
                self.subTest(said),
                mock.patch.multiple(
                    card,
                    card_answer=mock.Mock(return_value=there),
                    docker=mock.Mock(return_value=answer),
                ),
            ):
                self.assertEqual(card.has_card(), usable)


if __name__ == "__main__":
    main()

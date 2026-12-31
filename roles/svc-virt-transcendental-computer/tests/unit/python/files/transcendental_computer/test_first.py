import dataclasses
import io
from contextlib import redirect_stdout
from unittest import main, mock

from transcendental_computer import first
from transcendental_computer.machine.box import Box, OrderFailed
from transcendental_computer.senders import SenderError, Senders

from ._case import FILES, StationCase


class TestFirst(StationCase):
    def order(self, kind):
        """
        Args:
            kind: whose example is ordered; the program works on while the command waits.

        Returns:
            The exit code and what was printed.
        """
        senders, said = Senders(self.home / "etc", self.settings), io.StringIO()
        self.station.senders = senders.all
        with (
            mock.patch.object(first.time, "sleep", lambda _: self.station.turn()),
            redirect_stdout(said),
        ):
            code = first.run(self.settings, senders, FILES / "kinds", kind)
        return code, said.getvalue()

    def test_every_kind_has_an_example_that_can_be_ordered(self):
        self.settings = dataclasses.replace(self.settings, task_image="agents")
        self.start()
        for kind in self.kinds:
            if self.kinds[kind].asks_owner:
                Senders(self.home / "etc", self.settings).permit("first", kind, True)
            with self.subTest(kind):
                code, said = self.order(kind)
                self.assertFalse(code, said)
                self.assertRegex(said, "OK: the result lies in .*/first/results/")

    def test_a_failed_example_gives_the_reason_and_the_place_of_the_log(self):
        with mock.patch.object(
            Box, "run", side_effect=OrderFailed("the page is empty")
        ):
            code, said = self.order("film")
        self.assertEqual(code, 1)
        self.assertRegex(said, "FAIL: .*the page is empty.*The log lies in ")

    def test_an_unknown_kind_is_refused_with_the_known_ones(self):
        for kind in ("dance", "../kinds/film"):
            with (
                self.subTest(kind),
                self.assertRaisesRegex(SenderError, ", ".join(sorted(self.kinds))),
            ):
                self.order(kind)


if __name__ == "__main__":
    main()

import contextlib
import dataclasses
import io
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, mock

from transcendental_computer.machine import card, computer, heat
from transcendental_computer.settings import SettingsError, load

from .._case import FILES

ALONE = computer.Kept(0, 0, 0)


class TestReason(TestCase):
    def setUp(self):
        self.settings = dataclasses.replace(load(FILES), folder=Path("/"), checks={})
        self.patches, self.card = {"heat": None, "memory": 50}, (5, 15000)

    def reason(self, **checks):
        with (
            mock.patch.object(card, "card_answer", return_value=self.card),
            mock.patch.multiple(
                computer,
                **{
                    name: mock.Mock(return_value=value)
                    for name, value in self.patches.items()
                },
            ),
        ):
            return computer.reason_to_wait(
                dataclasses.replace(self.settings, checks=checks)
            )

    def test_only_what_the_mode_names_is_looked_at(self):
        self.assertEqual(self.reason(), "")
        self.assertIn("memory", self.reason(memory_percent=51))
        self.assertIn("disk", self.reason(disk_gigabytes=10**9))
        self.assertIn("graphics card", self.reason(card_percent=4))
        self.assertIn("graphics card", self.reason(card_megabytes=15001))
        self.assertEqual(
            self.reason(card_percent=5, card_megabytes=15000, memory_percent=50), ""
        )
        self.card = None
        self.assertEqual(self.reason(card_percent=4), "")

    def test_as_much_of_the_disk_is_missing_as_the_mode_wants_more(self):
        disk = SimpleNamespace(free=7 * 10**9)
        with mock.patch.object(computer.shutil, "disk_usage", return_value=disk):
            missing = [
                computer.disk_missing(dataclasses.replace(self.settings, checks=checks))
                for checks in ({}, {"disk_gigabytes": 7}, {"disk_gigabytes": 10})
            ]
            self.assertEqual(missing, [0, 0, 3 * 10**9])
            self.assertIn("only 7 GB", self.reason(disk_gigabytes=10))

    def test_the_hard_heat_limit_counts_in_both_modes(self):
        self.patches["heat"] = self.settings.stop_degrees + 1
        self.assertIn("degrees", self.reason())
        self.patches["heat"] = 95
        self.assertEqual(self.reason(), "")
        self.assertIn("degrees", self.reason(degrees=94))

    def test_the_memory(self):
        self.assertEqual(
            computer.memory(
                "MemTotal:       1000 kB\nMemAvailable:    299 kB\nHugePages:  0\n"
            ),
            29,
        )


class TestBeside(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home, self.now, self.spent, self.idle = Path(place.name), 0, 0, 0
        self.disk, self.card = 100, (5, 15000)
        settings = dataclasses.replace(load(FILES), folder=self.home)
        self.polite = settings.checks
        self.memory()
        self.pass_time(0, idle=8)
        self.patch(computer, "MEMINFO", self.home / "meminfo")
        self.patch(card, "card_answer", lambda: self.card)
        self.patch(computer.time, "monotonic", lambda: self.now)
        self.patch(computer.os, "cpu_count", lambda: 8)
        self.patch(computer.os, "sched_getaffinity", lambda _: range(8))
        self.patch(
            computer.shutil,
            "disk_usage",
            lambda _: SimpleNamespace(free=self.disk * 10**9),
        )
        self.computer = computer.Computer(settings, self.home)
        self.computer.load.clock = self.computer.view.clock = self.home / "stat"
        self.computer.guard.readings.extend([60] * 5)
        self.computer.begun()

    def patch(self, place, name, stand_in):
        patch = mock.patch.object(place, name, stand_in)
        patch.start()
        self.addCleanup(patch.stop)

    def memory(self, free=50, swap=0):
        (self.home / "meminfo").write_text(
            f"MemTotal: 100 kB\nMemAvailable: {free} kB\n"
            f"SwapTotal: 100 kB\nSwapFree: {100 - swap} kB\n",
            encoding="utf-8",
        )

    def pass_time(self, seconds, idle):
        """
        Args:
            seconds: that pass.
            idle: how many of the eight cores have nothing to do meanwhile.
        """
        self.now += seconds
        self.spent += 100 * seconds * (8 - idle)
        self.idle += 100 * seconds * idle
        (self.home / "stat").write_text(
            f"cpu  {self.spent} 0 0 {self.idle} 0 0 0 0 0 0\ncpu0 1 2 3\n",
            encoding="utf-8",
        )

    def look(self, idle=8, mode="polite"):
        """
        Args:
            idle: how many cores had nothing to do for long enough.
            mode: the one the owner chose.

        Returns:
            Why no box begins beside the first one, or nothing.
        """
        checks = self.polite if mode == "polite" else {"free_cores": 1}
        self.computer.settings = dataclasses.replace(
            self.computer.settings, mode=mode, checks=checks
        )
        self.pass_time(60, idle)
        self.computer.beside(1, ALONE)
        self.pass_time(60, idle)
        return self.computer.beside(1, ALONE)

    def test_a_box_begins_only_when_the_one_before_had_time_to_show_its_load(self):
        seen = []
        for _ in range(4):
            self.pass_time(5, idle=8)
            seen.append(self.computer.beside(1, ALONE))
        self.assertEqual(seen, [computer.NEW, computer.NEW, "", ""])
        self.computer.begun()
        self.assertEqual(self.computer.beside(2, ALONE), computer.NEW)
        self.pass_time(20, idle=1)
        self.assertIn("1.0 cores", self.computer.beside(2, ALONE))

    def test_a_short_silence_of_the_processor_does_not_count(self):
        self.pass_time(14, idle=0)
        self.computer.beside(1, ALONE)
        self.pass_time(5, idle=8)
        self.assertIn("cores are free", self.computer.beside(1, ALONE))

    def test_each_limit_of_the_polite_mode_counts(self):
        self.assertEqual(self.look(), "")
        self.assertIn("3.0 cores", self.look(idle=3))
        self.memory(free=29)
        self.assertIn("memory", self.look())
        self.memory(swap=78)
        self.assertIn("swap", self.look())
        self.memory()
        self.disk = 19
        self.assertIn("disk", self.look())
        self.disk = 100
        self.card = (81, 15000)
        self.assertIn("graphics card", self.look())
        self.card = (80, 1999)
        self.assertIn("graphics card", self.look())
        self.card = (80, 2000)
        self.assertEqual(self.look(), "")
        self.computer.guard.readings.extend([95] * 5)
        self.assertIn("95 degrees", self.look())

    def test_in_the_other_mode_others_do_not_count_but_the_hard_heat_limit_does(self):
        self.memory(swap=100)
        self.card = (100, 0)
        self.computer.guard.readings.extend([97] * 5)
        self.assertEqual(self.look(idle=1, mode="always"), "")
        self.assertIn("cores", self.look(idle=0, mode="always"))
        self.computer.guard.readings.extend([98] * 5)
        self.assertIn("98 degrees", self.look(mode="always"))

    def test_there_are_never_more_boxes_than_places_or_cores(self):
        self.assertEqual(self.look(), "")
        self.assertEqual(self.computer.beside(3, ALONE), "")
        self.assertEqual(self.computer.beside(4, ALONE), computer.TAKEN)
        self.computer.settings = dataclasses.replace(self.computer.settings, cores=2)
        self.assertEqual(self.computer.beside(2, ALONE), computer.TAKEN)

    def test_what_others_may_still_take_is_no_room_for_one_more(self):
        self.assertEqual(self.look(), "")
        for own, memory, disk, reason in (
            (10, 20, 80, ""),
            (10, 21, 0, computer.MEMORY_KEPT),
            (30, 20, 0, ""),
            (31, 20, 0, computer.MEMORY_KEPT),
            (99, 0, 0, ""),
            (10, 20, 81, computer.DISK_KEPT),
        ):
            kept = computer.Kept(own * 1024, memory * 1024, disk * 10**9)
            with self.subTest(kept):
                self.assertEqual(self.computer.beside(1, kept), reason)
        self.computer.settings = dataclasses.replace(self.computer.settings, checks={})
        kept = computer.Kept(10**6, 10**6, 10**12)
        self.assertEqual(self.computer.beside(1, kept), "")

    def test_several_orders_that_ask_do_not_measure_more_often(self):
        self.assertEqual(self.look(), "")
        asked = []
        self.patch(card, "card_answer", lambda: asked.append(1) or self.card)
        self.pass_time(60, idle=8)
        for own in (1, 2) * 50:
            self.computer.beside(1, computer.Kept(own, 0, 0))
        self.assertEqual(len(asked), 1)

    def test_no_box_begins_while_the_others_stand_still_for_the_heat(self):
        self.assertEqual(self.look(), "")
        self.computer.guard.hot = True
        self.assertEqual(self.computer.beside(1, ALONE), computer.COOLS)

    def test_after_a_standstill_the_load_has_to_show_anew(self):
        self.assertEqual(self.look(), "")
        self.settle("pause = false", "pause = true")
        self.pass_time(600, idle=8)
        self.assertEqual(self.computer.stands_still(), computer.PAUSED)
        self.settle("pause = false", "pause = false")
        self.assertEqual(self.computer.stands_still(), "")
        self.assertEqual(self.computer.beside(1, ALONE), computer.NEW)
        self.pass_time(20, idle=1)
        self.assertIn("1.0 cores", self.computer.beside(1, ALONE))

    def settle(self, old, new):
        """
        Args:
            old: a line of the shipped settings.
            new: what the owner writes there.
        """
        text = (FILES / "settings.toml").read_text("utf-8")
        text = text.replace("/var/lib/transcendental-computer", str(self.home))
        self.assertIn(old, text)
        (self.home / "settings.toml").write_text(text.replace(old, new), "utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as said:
            self.computer.refresh()
        return said.getvalue()

    def test_changed_settings_count_at_the_next_look(self):
        self.settle("at_once = 4", "at_once = 1")
        self.assertEqual(self.computer.beside(1, ALONE), computer.TAKEN)
        self.settle("\ncores = 1024", "\ncores = 3")
        self.assertEqual(self.computer.cores(), 3)
        self.settle("stop_degrees = 97", "stop_degrees = 90")
        self.assertEqual(self.computer.stands_still(), "")
        self.computer.guard.readings.extend([91] * 5)
        self.now += 2
        with mock.patch.object(heat, "degrees", lambda _: 91):
            self.assertEqual(self.computer.stands_still(), computer.COOLS)

    def test_damaged_settings_and_another_folder_change_nothing(self):
        self.settle("at_once = 4", "at_once = 2")
        said = self.settle("at_once = 4", "at_once = ")
        self.assertIn("stay as they were", said)
        self.assertEqual(self.computer.settings.at_once, 2)
        self.assertEqual(self.settle("at_once = 4", "at_once = "), "")
        said = self.settle(f'folder = "{self.home}"', 'folder = "/elsewhere"')
        self.assertIn("restart", said)
        self.assertEqual(self.computer.settings.folder, self.home)

    def test_a_pause_and_the_hours_of_rest_let_no_box_begin(self):
        self.assertEqual(self.look(), "")
        self.settle("pause = false", "pause = true")
        self.assertEqual(self.computer.wait(), computer.PAUSED)
        self.assertEqual(self.computer.beside(1, ALONE), computer.PAUSED)
        self.assertEqual(self.computer.stands_still(), computer.PAUSED)
        self.settle("from_hour = 0\nuntil_hour = 0", "from_hour = 22\nuntil_hour = 6")
        for hour, rests in ((21, False), (22, True), (0, True), (5, True), (6, False)):
            now = mock.Mock(return_value=SimpleNamespace(tm_hour=hour))
            with (
                self.subTest(hour),
                mock.patch.object(computer.time, "localtime", now),
            ):
                self.assertEqual(
                    self.computer.rests(), "it rests until 6 o'clock" * rests
                )
                self.assertEqual(self.computer.stands_still(), "")

    def test_the_same_hour_twice_means_no_rest(self):
        for hour in range(24):
            self.assertFalse(computer.resting(self.computer.settings, hour))

    def test_the_use_of_the_computer(self):
        self.memory(free=30, swap=20)
        self.pass_time(0, idle=8)
        self.assertIsNone(self.computer.use(card=False)["cores_in_use"])
        self.pass_time(10, idle=3)
        seen = self.computer.use(card=True)
        self.assertEqual(
            seen,
            {
                "cores": 8,
                "cores_in_use": 5.0,
                "cores_for_boxes": 8,
                "memory_percent_in_use": 70,
                "swap_percent_in_use": 20,
                "disk_gigabytes_free": 100,
                "degrees": 60,
                "graphics_card": {"percent_in_use": 5, "megabytes_free": 15000},
            },
        )

    def test_without_a_swap_none_of_it_is_used(self):
        self.assertEqual(computer.swap("SwapTotal: 0 kB\nSwapFree: 0 kB\n"), 0)


FOLDER = 'folder = "/var/lib/transcendental-computer"'


class TestSettings(TestCase):
    def test_a_missing_or_unknown_setting_is_named(self):
        good = (FILES / "settings.toml").read_text("utf-8")
        with tempfile.TemporaryDirectory() as place:
            (Path(place) / "link").symlink_to(place)
            for old, new, word in (
                ("keep_days = 14", "", "keep_days"),
                (FOLDER, f'folder = "{place}/link"', "links"),
                ("keep_days = 14", "keep_days = 0", "keep_days"),
                ("keep_days = 14", "keep_days = 14\ncolor = 3", "color"),
                ('mode = "polite"', 'mode = "rude"', "mode"),
                ("degrees = 94", "degree = 94", "degree"),
                ("go_on_degrees = 85", "go_on_degrees = 97", "go_on_degrees"),
                ("[sender]", "[senders]", "sender"),
            ):
                with self.subTest(new), self.assertRaisesRegex(SettingsError, word):
                    (Path(place) / "settings.toml").write_text(
                        good.replace(old, new), encoding="utf-8"
                    )
                    load(Path(place))


if __name__ == "__main__":
    main()

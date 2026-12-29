import dataclasses
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, mock

from transcendental_computer.machine import computer
from transcendental_computer.settings import SettingsError, load

from .._case import FILES


class TestHeat(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.sensors = Path(place.name)
        for number, kind in enumerate(("acpitz", "x86_pkg_temp")):
            zone = self.sensors / f"thermal/thermal_zone{number}"
            zone.mkdir(parents=True)
            (zone / "type").write_text(kind + "\n", encoding="utf-8")
        self.set(99, zone=0)

    def set(self, degrees, zone):
        (self.sensors / f"thermal/thermal_zone{zone}/temp").write_text(
            f"{degrees}000\n", encoding="utf-8"
        )

    def test_a_short_peak_does_not_make_the_processor_hot(self):
        self.set(71, zone=1)
        later = iter((97, 72, 70, 70, 70))
        with mock.patch.object(
            computer.time, "sleep", lambda _: self.set(next(later), zone=1)
        ):
            self.assertEqual(computer.heat(self.sensors), 71)

    def test_without_a_sensor_there_is_no_heat(self):
        self.assertIsNone(computer.heat(self.sensors / "nothing"))

    def chip(self, name, **files):
        """
        Args:
            name: what the kernel calls it.
            files: what stands in its files.
        """
        folder = self.sensors / "hwmon/hwmon3"
        folder.mkdir(parents=True, exist_ok=True)
        for file, text in ({"name": name} | files).items():
            (folder / file).write_text(f"{text}\n", encoding="utf-8")

    def test_a_processor_of_amd_has_its_sensor_in_another_place(self):
        self.set(40, zone=1)
        self.chip("nvme", temp1_input=99000)
        self.assertEqual(computer.degrees(self.sensors), 40)
        self.chip("k10temp", temp1_input=88125, temp1_label="Tctl")
        self.assertEqual(computer.degrees(self.sensors), 88)
        self.chip("k10temp", temp2_input=68125, temp2_label="Tdie")
        self.assertEqual(computer.degrees(self.sensors), 68)

    def test_the_work_stands_still_at_the_limit_and_goes_on_when_it_is_cool(self):
        guard, clock = computer.Guard(self.sensors, 97, 85), iter(range(0, 1000, 2))
        with mock.patch.object(computer.time, "monotonic", lambda: next(clock)):
            seen = []
            for degrees in [80, 99, 80, 80, 80] + [98] * 5 + [90] * 5 + [80] * 5:
                self.set(degrees, zone=1)
                seen.append(guard.too_hot())
        self.assertEqual(seen[:5], [False] * 5)
        self.assertEqual([seen[9], seen[14], seen[19]], [True, True, False])


class TestReason(TestCase):
    def setUp(self):
        self.settings = dataclasses.replace(load(FILES), folder=Path("/"), checks={})
        self.patches = {"heat": None, "memory": 50, "card_answer": (5, 15000)}

    def reason(self, **checks):
        with mock.patch.multiple(
            computer,
            **{
                name: mock.Mock(return_value=value)
                for name, value in self.patches.items()
            },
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
        self.patches["card_answer"] = None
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


class TestCard(TestCase):
    def test_a_card_counts_only_when_docker_can_hand_it_on(self):
        for card, said, there in (
            ((1, 2), {"Runtimes": {"runc": {}, "nvidia": {}}}, True),
            ((1, 2), {"DiscoveredDevices": [{"ID": "nvidia.com/gpu=0"}]}, True),
            ((1, 2), {"Runtimes": {"runc": {}}, "DiscoveredDevices": None}, False),
            (None, {"Runtimes": {"nvidia": {}}}, False),
        ):
            answer = SimpleNamespace(returncode=0, stdout=json.dumps(said))
            with (
                self.subTest(said),
                mock.patch.multiple(
                    computer,
                    card_answer=mock.Mock(return_value=card),
                    docker=mock.Mock(return_value=answer),
                ),
            ):
                self.assertEqual(computer.has_card(), there)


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

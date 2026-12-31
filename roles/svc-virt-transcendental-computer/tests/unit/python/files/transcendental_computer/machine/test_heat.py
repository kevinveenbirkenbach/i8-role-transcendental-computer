import tempfile
from pathlib import Path
from unittest import TestCase, main, mock

from transcendental_computer.machine import heat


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
            heat.time, "sleep", lambda _: self.set(next(later), zone=1)
        ):
            self.assertEqual(heat.heat(self.sensors), 71)

    def test_without_a_sensor_there_is_no_heat(self):
        self.assertIsNone(heat.heat(self.sensors / "nothing"))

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
        self.assertEqual(heat.degrees(self.sensors), 40)
        self.chip("k10temp", temp1_input=88125, temp1_label="Tctl")
        self.assertEqual(heat.degrees(self.sensors), 88)
        self.chip("k10temp", temp2_input=68125, temp2_label="Tdie")
        self.assertEqual(heat.degrees(self.sensors), 68)

    def test_a_device_that_goes_away_meanwhile_does_not_hide_the_processor(self):
        self.set(71, zone=1)
        true_word = heat.word

        def word(path):
            if path.parent.name == "thermal_zone0":
                raise FileNotFoundError(path)
            return true_word(path)

        with mock.patch.object(heat, "word", word):
            self.assertEqual(heat.degrees(self.sensors), 71)
        (self.sensors / "thermal/thermal_zone1/temp").unlink()
        with self.assertRaises(FileNotFoundError):
            heat.degrees(self.sensors)

    def test_the_work_stands_still_at_the_limit_and_goes_on_when_it_is_cool(self):
        guard, clock = heat.Guard(self.sensors, 97, 85), iter(range(0, 1000, 2))
        with mock.patch.object(heat.time, "monotonic", lambda: next(clock)):
            seen = []
            for degrees in [80, 99, 80, 80, 80] + [98] * 5 + [90] * 5 + [80] * 5:
                self.set(degrees, zone=1)
                seen.append(guard.too_hot())
        self.assertEqual(seen[:5], [False] * 5)
        self.assertEqual([seen[9], seen[14], seen[19]], [True, True, False])


if __name__ == "__main__":
    main()

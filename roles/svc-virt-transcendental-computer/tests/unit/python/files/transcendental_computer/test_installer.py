import contextlib
import fcntl
import functools
import io
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, mock

from transcendental_computer import installer
from transcendental_computer.settings import SettingsError, load
from transcendental_computer.settings_text import LOCK

from ._case import FILES


def fail_at(broken, *words):
    if words[1] == broken:
        raise installer.Missing(broken)


class TestNeeds(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = Path(place.name)
        self.release, self.devices = self.home / "os-release", self.home / "devices"
        self.system("ID=ubuntu\nID_LIKE=debian\n")
        self.there = {"docker", "rsync", "rrsync", "nvidia-ctk"}
        self.code = 0

    def system(self, text):
        self.release.write_text(text, encoding="utf-8")

    def plug_in(self, vendor, kind):
        device = self.devices / f"{vendor}{kind}"
        device.mkdir(parents=True)
        (device / "vendor").write_text(vendor + "\n", encoding="utf-8")
        (device / "class").write_text(kind + "\n", encoding="utf-8")

    def needs(self):
        with (
            mock.patch.object(
                installer.shutil,
                "which",
                lambda name: name if name in self.there else None,
            ),
            mock.patch.object(
                installer, "docker", lambda *_: SimpleNamespace(returncode=self.code)
            ),
        ):
            return installer.look_for_needs(self.devices, self.release)

    def test_a_missing_docker_is_named_with_the_way_for_this_system(self):
        self.there.remove("docker")
        for text, way in (
            ("ID=debian\n", "apt install docker.io"),
            ("ID=arch\n", "pacman -S docker"),
            ("ID=other\n", "https://docs.docker.com"),
        ):
            self.system(text)
            with self.subTest(text), self.assertRaisesRegex(installer.Missing, way):
                self.needs()

    def test_a_docker_that_sleeps_and_a_missing_rsync_are_named(self):
        self.code = 1
        with self.assertRaisesRegex(installer.Missing, "does not answer"):
            self.needs()
        self.code = 0
        self.there.remove("rrsync")
        with self.assertRaisesRegex(installer.Missing, "apt install rsync"):
            self.needs()

    def test_the_toolkit_is_named_only_with_an_nvidia_card(self):
        self.there.remove("nvidia-ctk")
        self.plug_in("0x8086", "0x030000")
        self.plug_in("0x10de", "0x040300")
        self.assertEqual(self.needs(), [])
        self.plug_in("0x10de", "0x030200")
        self.assertRegex(
            self.needs()[0], "Container Toolkit is missing.*https://docs.nvidia.com"
        )
        self.there.add("nvidia-ctk")
        self.assertEqual(self.needs(), [])


class TestInstall(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home, self.calls = Path(place.name), []
        settings = (
            (FILES / "settings.toml")
            .read_text("utf-8")
            .replace("/var/lib", str(self.home / "lib"))
        )
        self.etc = self.home / "etc"
        self.etc.mkdir()
        (self.etc / "settings.toml").write_text(settings, encoding="utf-8")
        patch = mock.patch.multiple(
            installer,
            PROGRAM=self.home / "program",
            COMMAND=self.home / "bin/transcendental-computer",
            UNIT=self.home / "unit/transcendental-computer.service",
            look_for_needs=lambda *_: [],
            run=lambda *words: self.calls.append(words[1]),
        )
        patch.start()
        self.addCleanup(patch.stop)
        root = mock.patch.object(installer.os, "geteuid", lambda: 0)
        root.start()
        self.addCleanup(root.stop)

    def install(self):
        self.calls.clear()
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            installer.install(self.etc, FILES)
        return said.getvalue()

    def state(self):
        return {
            str(path): (path.stat().st_mtime_ns, path.stat().st_mode)
            for path in self.home.rglob("*")
        }

    def test_a_second_run_changes_nothing(self):
        self.assertIn("installed", self.install())
        self.assertIn("restart", self.calls)
        (self.home / "program/python/__pycache__").mkdir()
        before = self.state()
        self.assertIn("nothing changed", self.install())
        self.assertNotIn("restart", self.calls)
        self.assertEqual(self.state(), before)

    def test_settings_of_the_owner_stay(self):
        path = self.etc / "settings.toml"
        path.write_text(
            path.read_text("utf-8").replace("polite", "always", 1), encoding="utf-8"
        )
        mine = path.read_text("utf-8")
        self.install()
        self.assertEqual(path.read_text("utf-8"), mine)

    def test_an_update_brings_new_settings_to_the_old_ones_and_says_so(self):
        path = self.etc / "settings.toml"
        whole = path.read_text("utf-8")
        head, _, rest = whole.partition("[boxes]\n")
        old = head + "[polite]" + rest.partition("[polite]")[2]
        path.write_text(old, encoding="utf-8")
        with self.assertRaisesRegex(SettingsError, "boxes"):
            load(self.etc)
        self.assertRegex(self.install(), "NOTE: .* new settings now: boxes.at_once")
        self.assertEqual(load(self.etc).at_once, load(FILES).at_once)
        self.assertIn("nothing changed", self.install())

    def test_no_other_program_changes_the_settings_during_an_update(self):
        path = self.etc / "settings.toml"
        head, _, rest = path.read_text("utf-8").partition("[rest]\n")
        old = head + "[polite]" + rest.partition("[polite]")[2]
        path.write_text(old, encoding="utf-8")
        write = installer.settings_text.write

        def busy(*words):
            number = os.open(self.etc / LOCK, os.O_RDWR)
            self.addCleanup(os.close, number)
            with self.assertRaises(BlockingIOError):
                fcntl.flock(number, fcntl.LOCK_EX | fcntl.LOCK_NB)
            write(*words)

        with mock.patch.object(installer.settings_text, "write", busy):
            self.assertIn("rest.pause", self.install())
        self.assertFalse(load(self.etc).pause)

    def test_a_changed_file_is_put_right_and_an_old_one_goes(self):
        self.install()
        (self.home / "program/kinds/film/kind.toml").write_text("x", encoding="utf-8")
        (self.home / "program/kinds/old").mkdir()
        self.assertIn("installed", self.install())
        self.assertTrue(installer.same(FILES / "kinds", self.home / "program/kinds"))

    def test_an_update_that_broke_off_is_finished_by_the_next_run(self):
        self.install()
        (self.home / "program/kinds/film/kind.toml").write_text("x", encoding="utf-8")
        for broken in ("build", "restart"):
            with (
                self.subTest(broken),
                mock.patch.object(installer, "run", functools.partial(fail_at, broken)),
                self.assertRaises(installer.Missing),
            ):
                self.install()
        self.assertIn("installed", self.install())
        self.assertIn("restart", self.calls)
        self.assertIn("nothing changed", self.install())

    def test_only_another_folder_ends_the_boxes_that_work(self):
        self.install()
        path, lib = self.etc / "settings.toml", str(self.home / "lib")
        for old, new, restarts in (
            ("polite", "always", False),
            (lib, f"{lib}-2", True),
            ("always", "polite", False),
        ):
            text = path.read_text("utf-8").replace(old, new, 1)
            path.write_text(text, encoding="utf-8")
            self.install()
            with self.subTest(new):
                self.assertEqual("restart" in self.calls, restarts)

    def test_a_folder_with_files_of_somebody_else_is_refused(self):
        work = self.home / "lib/transcendental-computer/work"
        work.mkdir(parents=True)
        (work / "mine.txt").touch()
        with self.assertRaisesRegex(SettingsError, "holds other files"):
            self.install()
        self.assertEqual(self.calls, [])

    def uninstall(self):
        senders = SimpleNamespace(all=list)
        with (
            contextlib.redirect_stdout(io.StringIO()),
            mock.patch.object(installer.subprocess, "run"),
            mock.patch.object(installer, "docker"),
        ):
            installer.uninstall(self.etc, load(self.etc), senders)

    def test_only_work_of_this_program_is_removed(self):
        self.install()
        settings = load(self.etc)
        text = (self.etc / "settings.toml").read_text("utf-8")
        self.uninstall()
        self.assertEqual((settings.work.exists(), self.etc.exists()), (False, False))
        for each in ("own/work", "program/kinds"):
            (self.home / each).mkdir(parents=True)
        self.etc.mkdir()
        (self.etc / "settings.toml").write_text(
            text.replace(str(settings.folder), str(self.home / "own")), "utf-8"
        )
        self.uninstall()
        self.assertTrue((self.home / "own/work").exists())


if __name__ == "__main__":
    main()

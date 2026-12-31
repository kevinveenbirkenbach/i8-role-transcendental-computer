import fcntl
import os
import tempfile
import threading
import tomllib
from pathlib import Path
from unittest import TestCase, main, mock

from transcendental_computer.settings_text import (
    LOCK,
    NotChanged,
    complete,
    held,
    put,
    read,
    write,
)

from .._case import FILES

MINE = """# my computer
mode = "polite"   # while I work

keep_days = 14
[boxes] # all of them
  at_once = 4

# only by day
[polite]
degrees = 94
"""


class TestPut(TestCase):
    def test_one_value_changes_and_every_other_sign_stays(self):
        for name, value, old, new in (
            ("mode", "always", '"polite"', '"always"'),
            ("boxes.at_once", 2, "at_once = 4", "at_once = 2"),
            ("polite.degrees", 80, "degrees = 94", "degrees = 80"),
            ("keep_days", 3, "keep_days = 14", "keep_days = 3"),
        ):
            for text in (MINE, MINE.replace("\n", "\r\n"), MINE.rstrip("\n")):
                with self.subTest(name):
                    self.assertEqual(put(text, name, value), text.replace(old, new, 1))

    def test_a_missing_line_comes_to_the_end_of_its_table(self):
        self.assertEqual(
            put(MINE, "boxes.cores", 8),
            MINE.replace("at_once = 4\n", "at_once = 4\ncores = 8\n"),
        )
        self.assertEqual(
            put(MINE, "look_seconds", 8),
            MINE.replace("keep_days = 14\n", "keep_days = 14\nlook_seconds = 8\n"),
        )
        self.assertEqual(
            put(MINE, "rest.pause", True), f"{MINE}\n[rest]\npause = true\n"
        )
        self.assertEqual(tomllib.loads(put("", "keep_days", 1)), {"keep_days": 1})

    def test_what_cannot_be_changed_line_by_line_is_refused_and_not_damaged(self):
        for text, name in (
            ("boxes.at_once = 4\n", "boxes.at_once"),
            ("boxes = { at_once = 4 }\n", "boxes.at_once"),
            ('"keep_days" = 14\n', "keep_days"),
            ('about = """\nkeep_days = 1\n"""\nkeep_days = 2\n', "keep_days"),
        ):
            with self.subTest(text), self.assertRaisesRegex(NotChanged, name):
                put(text, name, 3)


class TestComplete(TestCase):
    def test_settings_of_an_older_version_get_the_new_tables_and_keep_the_rest(self):
        shipped = (FILES / "settings.toml").read_text("utf-8")
        text, names = complete(MINE.replace("[boxes]", "[other]"), shipped)
        self.assertIn("boxes.at_once", names)
        self.assertIn("polite.free_cores", names)
        self.assertNotIn("polite.degrees", names)
        self.assertNotIn("polite.memory_percent", names)
        new, old = tomllib.loads(text), tomllib.loads(shipped)
        self.assertEqual(new["boxes"], old["boxes"])
        self.assertEqual(new["polite"]["degrees"], 94)
        self.assertEqual(complete(text, shipped), (text, []))

    def test_a_line_the_owner_left_out_stays_out(self):
        shipped = (FILES / "settings.toml").read_text("utf-8")
        text = shipped.replace("swap_percent = 77\n", "")
        self.assertEqual(complete(text, shipped), (text, []))


class TestWrite(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = Path(place.name)
        self.path = self.home / "settings.toml"
        self.path.write_text("old", encoding="utf-8")
        self.path.chmod(0o604)

    def test_the_rights_stay_and_a_link_stays_a_link(self):
        link = self.home / "link.toml"
        link.symlink_to(self.path)
        write(link, "new")
        self.assertTrue(link.is_symlink())
        self.assertEqual(self.path.read_text("utf-8"), "new")
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o604)
        self.assertEqual(
            {each.name for each in self.home.iterdir()}, {"link.toml", "settings.toml"}
        )

    def test_whatever_breaks_off_leaves_the_old_file_whole(self):
        for place, name in (
            (os, "fsync"),
            (os, "fchmod"),
            (Path, "replace"),
        ):
            with (
                self.subTest(name),
                mock.patch.object(place, name, side_effect=OSError("no space")),
                self.assertRaises(OSError),
            ):
                write(self.path, "new")
            self.assertEqual(self.path.read_text("utf-8"), "old")
        write(self.path, "new")
        self.assertEqual(self.path.read_text("utf-8"), "new")

    def test_a_file_that_is_no_text_is_named(self):
        self.path.write_bytes(b'mode = "\xff"')
        with self.assertRaisesRegex(NotChanged, "settings.toml"):
            read(self.path)

    def test_no_other_account_can_keep_the_lock(self):
        number = os.open(self.home, os.O_RDONLY)
        self.addCleanup(os.close, number)
        fcntl.flock(number, fcntl.LOCK_EX)
        done = threading.Event()

        def change():
            with held(self.home):
                done.set()

        threading.Thread(target=change, daemon=True).start()
        self.assertTrue(done.wait(20))
        self.assertEqual((self.home / LOCK).stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    main()

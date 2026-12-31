import dataclasses
import tempfile
from pathlib import Path
from unittest import TestCase, main, mock

from transcendental_computer import senders
from transcendental_computer.settings import load

from ._case import FILES

KEY = "ssh-ed25519 " + "A" * 68


class TestSenders(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = Path(place.name).resolve()
        settings = dataclasses.replace(load(FILES), folder=self.home / "state")
        settings.senders.mkdir(parents=True)
        self.senders, self.calls = senders.Senders(self.home / "etc", settings), []
        patch = mock.patch.object(senders, "system", self.system)
        patch.start()
        self.addCleanup(patch.stop)
        self.owners = {}
        patch = mock.patch.object(senders.os, "chown", self.chown)
        patch.start()
        self.addCleanup(patch.stop)

    def chown(self, path, owner, group):
        self.owners[Path(path).name] = (owner, group)

    def system(self, *words, check):
        self.calls.append(words[0])
        here = {"-u": 1001, "-g": 1002}.get(words[1])
        return mock.Mock(returncode=0 if check else 2, stdout=str(here))

    def refused(self, word, name, key, folder):
        with self.assertRaisesRegex(senders.SenderError, word):
            self.senders.add(name, key, folder)

    def test_a_key_opens_one_command_and_nothing_else(self):
        self.senders.add("pi", KEY + " me@home", "")
        line = (self.home / "etc/keys/pi/.ssh/authorized_keys").read_text("utf-8")
        self.assertEqual(line, f'restrict,command="{senders.COMMAND} door pi" {KEY}\n')
        self.assertEqual(self.senders.one("pi").account, "tc-pi")

    def test_what_is_no_key_or_no_name_is_refused(self):
        for key in (
            "ssh-ed25519 short",
            KEY + "\nssh-rsa " + "B" * 60,
            'command="sh" ' + KEY,
            "-----BEGIN OPENSSH PRIVATE KEY-----",
        ):
            with self.subTest(key[:20]):
                self.refused("public SSH key", "pi", key, "")
        for name in ("Pi", "../pi", "pi pi", "", "1pi", "p" * 26):
            with self.subTest(name):
                self.refused("letters", name, KEY, "")
        self.assertEqual(self.senders.all(), [])

    def test_a_folder_of_the_cloud_belongs_to_one_sender(self):
        cloud = self.home / "cloud"
        cloud.mkdir()
        self.senders.add("pi", "", str(cloud))
        self.assertTrue((cloud / "orders").is_dir() and (cloud / "results").is_dir())
        self.refused("belongs to pi", "other", "", str(cloud))
        self.refused("whole path", "other", "", "cloud")
        (self.home / "way").symlink_to(cloud)
        self.refused("without links", "other", "", str(self.home / "way"))
        self.refused("another way", "pi", KEY, "")

    def test_a_removed_sender_leaves_orders_closed_for_others(self):
        sender = self.senders.add("pi", KEY, "")
        (sender.folder / "orders/one").mkdir()
        self.assertEqual(
            self.owners,
            {
                "pi": (0, 1002),
                "results": (0, 1002),
                "orders": (1001, 1002),
                "places": (1001, 1002),
            },
        )
        self.senders.remove("pi")
        self.assertEqual(self.senders.all(), [])
        self.assertFalse((self.home / "etc/keys/pi").exists())
        self.assertTrue((sender.folder / "orders/one").is_dir())
        self.assertEqual(self.owners["pi"], (0, 0))
        self.assertEqual(sender.folder.stat().st_mode & 0o777, 0o700)
        with self.assertRaises(senders.SenderError):
            self.senders.remove("pi")

    def test_a_sender_that_is_removed_meanwhile_does_not_hide_the_others(self):
        self.senders.add("pi", KEY, "")
        (self.senders.list / "gone.json").symlink_to(self.home / "nothing")
        self.assertEqual([each.name for each in self.senders.all()], ["pi"])

    def test_adding_twice_changes_nothing(self):
        first = self.senders.add("pi", KEY, "")
        self.assertEqual(
            (self.senders.add("pi", KEY, ""), len(self.senders.all())), (first, 1)
        )


if __name__ == "__main__":
    main()

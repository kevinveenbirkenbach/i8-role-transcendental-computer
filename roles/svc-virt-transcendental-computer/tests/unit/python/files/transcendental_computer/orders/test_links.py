import os
from unittest import main

from transcendental_computer.machine import maker
from transcendental_computer.orders import order
from transcendental_computer.senders import Sender

from .._case import StationCase


class TestLinks(StationCase):
    def setUp(self):
        super().setUp()
        self.pi = self.sender("pi")
        self.secret = self.home / "secret"
        self.secret.write_text("mine", encoding="utf-8")

    def refused(self, name):
        self.assertEqual(self.boxes, [])
        self.assertRegex(
            (self.answer(self.pi, name) / "FAILED").read_text("utf-8"),
            r"^[^\n]*not a plain file\n$",
        )

    def test_a_link_a_second_name_and_a_device_end_the_order(self):
        for name, make in (
            ("link", lambda path: path.symlink_to(self.secret)),
            ("folder", lambda path: path.symlink_to(self.home)),
            ("second", lambda path: path.hardlink_to(self.secret)),
            ("pipe", os.mkfifo),
        ):
            with self.subTest(name):
                make(self.put(self.pi, name) / "extra")
                self.work()
                self.refused(name)

    def test_an_order_that_is_a_link_itself_is_not_looked_at(self):
        elsewhere = self.home / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "READY").touch()
        (self.pi.folder / "orders/one").symlink_to(elsewhere)
        self.work()
        self.assertEqual(
            (self.boxes, self.answer(self.pi, "one").exists()), ([], False)
        )

    def test_a_file_swapped_for_a_link_while_it_is_copied_is_not_read(self):
        page = self.put(self.pi, "one") / "index.html"
        self.secret.write_text(page.read_text("utf-8"), encoding="utf-8")

        def listing(*words):
            found = order.listing(*words)
            page.unlink()
            page.symlink_to(self.secret)
            return found

        self.patch(maker, "listing", listing)
        self.turns(1)
        self.assertEqual(
            (self.boxes, self.status(self.pi, "one")["state"]), ([], "waiting")
        )

    def test_a_link_among_the_results_leads_nowhere(self):
        elsewhere = self.home / "elsewhere"
        elsewhere.mkdir()
        self.put(self.pi, "one")
        self.answer(self.pi, "one").symlink_to(elsewhere)
        self.turns(3)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_a_linked_file_among_the_results_is_replaced_and_not_written(self):
        self.put(self.pi, "one")
        self.answer(self.pi, "one").mkdir()
        for name in ("film.mp4", "status.json", "log.txt", ".draft"):
            (self.answer(self.pi, "one") / name).symlink_to(self.secret)
        self.work()
        self.assertEqual(self.secret.read_text("utf-8"), "mine")
        self.assertEqual(
            (self.answer(self.pi, "one") / "film.mp4").read_bytes(), b"data"
        )

    def test_deleting_does_not_follow_a_link(self):
        folder = self.put(self.pi, "one")
        self.work()
        keep = self.home / "keep"
        keep.mkdir()
        (keep / "file").touch()
        (folder / "away").symlink_to(keep)
        self.station.book.notes["pi", "one"].delete_on = "2000-01-01"
        self.station.look()
        self.assertEqual((folder.exists(), (keep / "file").exists()), (False, True))

    def test_a_name_with_two_dots_in_the_sums_reaches_nothing(self):
        folder = self.put(self.pi, "one")
        with (folder / "SHA256SUMS").open("a", encoding="utf-8") as sums:
            sums.write(f"{'0' * 64}  ../../../secret\n")
        self.turns(1)
        self.assertEqual(
            (self.boxes, self.status(self.pi, "one")["state"]), ([], "waiting")
        )

    def test_the_folders_of_a_sender_may_be_links_to_nowhere_good(self):
        elsewhere = self.home / "elsewhere"
        elsewhere.mkdir()
        self.put(self.pi, "one")
        (self.pi.folder / "results").rmdir()
        (self.pi.folder / "results").symlink_to(elsewhere)
        self.turns(3)
        self.assertEqual((list(elsewhere.iterdir()), self.boxes), ([], []))

    def test_a_link_above_the_folder_of_a_sender_leads_nowhere(self):
        elsewhere = self.home / "elsewhere"
        (elsewhere / "pi/orders").mkdir(parents=True)
        (elsewhere / "pi/results/one").mkdir(parents=True)
        cloud = self.home / "cloud"
        cloud.mkdir()
        self.senders[0] = Sender("pi", cloud / "pi", "")
        (self.pi.folder).rename(cloud / "pi")
        self.put(self.senders[0], "one")
        self.station.look()
        cloud.rename(self.home / "old")
        cloud.symlink_to(elsewhere)
        self.work()
        self.assertEqual(self.boxes, [])
        self.assertTrue((elsewhere / "pi/results/one").is_dir())


if __name__ == "__main__":
    main()

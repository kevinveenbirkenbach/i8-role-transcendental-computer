import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase, main

from transcendental_computer.senders import is_order

from ._case import FILES


class TestOrderScript(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        home = Path(place.name).resolve()
        self.cloud, self.folder = home / "cloud", home / "my film"
        for name in ("orders", "results"):
            (self.cloud / name).mkdir(parents=True)
        shutil.copytree(FILES / "kinds/film/example", self.folder)

    def order(self):
        """Returns: the exit code of the script, which looks once and does not wait. What it said is kept."""
        words = ["sh", FILES / "sender/order.sh", self.cloud, self.folder, "0"]
        answer = subprocess.run(words, capture_output=True, text=True, check=False)
        self.said = answer.stderr
        return answer.returncode

    def answer(self, *names):
        """
        Args:
            names: of the files that have arrived from the big computer.
        """
        order = next((self.cloud / "orders").iterdir())
        self.assertTrue((order / "READY").exists())
        answer = self.cloud / "results" / order.name
        answer.mkdir(exist_ok=True)
        whole = {"film.mp4": b"film", "DONE": b"", "FAILED": b"no page\n"}
        whole["SHA256SUMS"] = (
            f"{hashlib.sha256(b'film').hexdigest()}  film.mp4\n".encode()
        )
        for name in names:
            (answer / name).write_bytes(whole[name])
        return answer

    def test_done_counts_only_when_every_file_has_arrived_whole(self):
        self.assertEqual(self.order(), 3)
        for names in (("DONE",), ("SHA256SUMS",)):
            self.answer(*names)
            self.assertEqual(self.order(), 3, names)
        film = self.answer("film.mp4") / "film.mp4"
        film.write_bytes(b"fil")
        self.assertEqual(self.order(), 3)
        film.write_bytes(b"film")
        self.assertEqual(self.order(), 0)
        self.assertTrue(list(self.folder.parent.glob("my film-result/*/film.mp4")))

    def test_a_failed_order_and_a_wrong_use_have_codes_of_their_own(self):
        self.order()
        self.answer("film.mp4", "SHA256SUMS", "FAILED")
        self.assertEqual(self.order(), 1)
        (self.folder / "order.json").unlink()
        self.assertEqual(self.order(), 2)

    def test_every_name_of_a_folder_gives_an_order_the_big_computer_takes(self):
        for name in ("_one", ".two", "Übung", "drei & vier"):
            with self.subTest(name):
                self.folder = self.folder.rename(self.folder.with_name(name))
                self.assertEqual(self.order(), 3)
        names = [each.name for each in (self.cloud / "orders").iterdir()]
        self.assertEqual([is_order(name) for name in names], [True] * 4)

    def test_an_order_that_cannot_be_brought_again_is_known_by_its_status(self):
        self.order()
        order = next((self.cloud / "orders").iterdir())
        (self.cloud / "results" / order.name).mkdir()
        shutil.rmtree(self.cloud / "orders")
        (self.cloud / "orders").touch()
        self.assertEqual(self.order(), 3)
        self.assertIn("not there yet", self.said)
        (self.cloud / "results" / order.name / "status.json").write_text("{}")
        self.assertEqual(self.order(), 3)
        self.assertIn("goes on without this computer", self.said)


if __name__ == "__main__":
    main()

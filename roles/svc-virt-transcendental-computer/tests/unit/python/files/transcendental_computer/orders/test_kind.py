import shutil
import tempfile
from pathlib import Path
from unittest import TestCase, main

from transcendental_computer.orders.kind import KindError, Refused, read, read_all

from .._case import FILES, FILM

VIDEO = {"video": "clip.mkv", "format": "mp4", "height": 240, "quality": "normal"}


class TestCheck(TestCase):
    def setUp(self):
        kinds = read_all(FILES / "kinds")
        self.film, self.video = kinds["film"], kinds["video"]
        self.paper = {name: value for name, value in FILM.items() if name != "kind"}

    def refused(self, kind, paper, word):
        with self.assertRaisesRegex(Refused, word):
            kind.check(paper, {"index.html", "clip.mkv", "order.json"})

    def test_a_film_with_values_inside_its_limits(self):
        self.film.check(self.paper, {"index.html"})
        for change in (
            {"width": 15},
            {"width": 641},
            {"width": 640.0},
            {"width": True},
            {"pictures": 0},
            {"pictures": 100001},
            {"page": "order.json"},
        ):
            with self.subTest(change):
                self.refused(self.film, self.paper | change, next(iter(change)))
        del self.paper["height"]
        self.refused(self.film, self.paper, "height")

    def test_a_video_takes_only_what_the_lists_name(self):
        self.video.check(VIDEO | {"start": 0.5, "end": 2}, {"clip.mkv"})
        for change in (
            {"format": "mp4 -i /etc/passwd"},
            {"height": 241},
            {"height": "240"},
            {"quality": "best"},
            {"start": -1},
            {"end": float("nan")},
            {"video": "-i"},
            {"options": "-vf drawtext"},
        ):
            with self.subTest(change):
                self.refused(self.video, VIDEO | change, next(iter(change)))
        self.refused(
            self.video, VIDEO | {"start": 3, "end": 3}, "end must be above start"
        )

    def test_the_pieces_of_a_film_hold_every_picture_once(self):
        spans = self.film.spans(self.paper | {"pictures": 1001})
        pictures = [
            each for first, many in spans for each in range(first, first + many)
        ]
        self.assertEqual(pictures, list(range(1001)))
        self.assertGreater(len(spans), 1)
        self.assertEqual(self.video.spans(VIDEO), [])

    def test_only_named_results_are_taken(self):
        for name in (
            "DONE",
            "FAILED",
            "status.json",
            "report.json",
            "../film.mp4",
            ".film.mp4",
            "other.mp4",
            "film.mp4/x",
        ):
            with self.subTest(name):
                self.assertFalse(self.film.takes(name, piece=False))
        self.assertTrue(self.film.takes("film.mp4", piece=False))
        self.assertFalse(self.film.takes("film.mp4", piece=True))


class TestDescription(TestCase):
    def test_a_wrong_description_is_named(self):
        with tempfile.TemporaryDirectory() as place:
            folder = Path(place) / "film"
            shutil.copytree(FILES / "kinds/film", folder)
            path = folder / "kind.toml"
            good = path.read_text("utf-8")
            for old, new in (
                ("minutes = 1440", ""),
                ('type = "file"', 'type = "path"'),
                ('field = "pictures"', 'field = "page"'),
                ("card = true", 'card = "yes"'),
                ("least = 16", 'least = "16"'),
                ("about", "abuot"),
            ):
                with self.subTest(old), self.assertRaises(KindError):
                    path.write_text(good.replace(old, new, 1), encoding="utf-8")
                    read(folder)
            path.write_text(good, encoding="utf-8")
            self.assertEqual(read(folder).name, "film")


if __name__ == "__main__":
    main()

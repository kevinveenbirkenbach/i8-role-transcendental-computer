import json
import shutil
from unittest import main

from transcendental_computer import first

from ._case import FILES, BoxCase, docker


class TestKinds(BoxCase):
    def example(self, kind, name, **changes):
        folder = self.sender.folder / "orders" / name
        shutil.copytree(FILES / "kinds" / kind / "example", folder)
        paper = json.loads((folder / "order.json").read_text("utf-8")) | changes
        (folder / "order.json").write_text(json.dumps(paper), encoding="utf-8")
        first.seal(folder)
        return folder

    def measure(self, path):
        words = (
            "-v",
            "error",
            "-count_frames",
            "-select_streams",
            "v",
            "-show_entries",
            "stream=nb_read_frames,width,height,codec_name",
            "-of",
            "json",
        )
        mount = (
            "--rm",
            "--user=0",
            f"--volume={path.parent}:/seen:ro",
            "--entrypoint=ffprobe",
            self.known["video"].image,
        )
        seen = docker("run", *mount, *words, f"/seen/{path.name}")
        self.assertEqual((seen.returncode, seen.stderr), (0, ""))
        return json.loads(seen.stdout)["streams"][0]

    def count(self, runs, stop):
        """
        Args:
            runs: gets what each box is told.
            stop: how many boxes there are before the program is stopped, or nothing.
        """
        true_begin = self.station.maker.begin

        def begin(work):
            if len(runs) == stop:
                runs.append("stop")
                raise SystemExit
            runs.append(work.next()[0])
            true_begin(work)

        self.station.maker.begin = begin

    def pictures(self, path):
        """
        Args:
            path: of a film.

        Returns:
            One sum for each of its pictures, in their order.
        """
        mount = (
            "--rm",
            "--user=0",
            f"--volume={path.parent}:/seen:ro",
            "--entrypoint=ffmpeg",
            self.known["video"].image,
        )
        words = ("-v", "error", "-i", f"/seen/{path.name}", "-f", "framemd5", "-")
        seen = docker("run", *mount, *words)
        self.assertEqual((seen.returncode, seen.stderr), (0, ""))
        lines = seen.stdout.splitlines()
        return [line.split(",")[-1].strip() for line in lines if line[0] != "#"]

    def test_a_film_from_several_boxes_at_once_is_the_same_as_from_one(self):
        self.known["film"].pieces["size"] = 20
        self.addCleanup(self.known["film"].pieces.update, size=500)
        films = []
        for name, self.places in (("one", 1), ("three", 3)):
            self.example("film", name, pictures=50)
            self.station.turn()
            films.append(self.pictures(self.answer(name) / "film.mp4"))
        self.assertEqual(len(films[0]), 50)
        self.assertEqual(films[0], films[1])

    def test_a_film_has_exactly_the_ordered_pictures_and_goes_on_after_a_stop(self):
        self.known["film"].pieces["size"] = 20
        self.addCleanup(self.known["film"].pieces.update, size=500)
        self.example("film", "film", pictures=50)
        runs = []
        self.count(runs, stop=1)
        with self.assertRaises(SystemExit):
            self.station.turn()
        self.start()
        self.count(runs, stop=None)
        self.station.turn()
        self.assertEqual(
            runs,
            [("piece", 0, 20), "stop", ("piece", 20, 20), ("piece", 40, 10), ("make",)],
        )
        film = self.measure(self.answer("film") / "film.mp4")
        self.assertEqual(
            (film["nb_read_frames"], film["width"], film["height"]), ("50", 640, 360)
        )

    def test_a_page_without_pictures_fails_with_one_sentence(self):
        folder = self.sender.folder / "orders/film"
        folder.mkdir()
        (folder / "index.html").write_text(
            "<script>window.frame = () => 'no picture'</script>", encoding="utf-8"
        )
        shutil.copyfile(FILES / "kinds/film/example/order.json", folder / "order.json")
        first.seal(folder)
        self.station.turn()
        self.assertIn(
            "gave no PNG", (self.answer("film") / "FAILED").read_text("utf-8")
        )

    def test_a_video_is_cut_and_made_larger(self):
        for name in ("mp4", "mkv", "mov"):
            self.example("video", name, format=name, height=360, start=0.5, end=1.5)
            self.station.turn()
            with self.subTest(name):
                video = self.measure(self.answer(name) / f"video.{name}")
                self.assertEqual(
                    (video["nb_read_frames"], video["height"], video["codec_name"]),
                    ("12", 360, "h264"),
                )

    def test_a_cut_behind_the_end_fails_and_no_text_becomes_a_video(self):
        self.example("video", "tiny", start=0.00001)
        self.station.turn()
        self.assertEqual(self.status("tiny")["state"], "done")
        self.example("video", "late", start=100, end=101)
        self.station.turn()
        self.assertEqual(self.status("late")["state"], "failed")
        folder = self.example("video", "text")
        (folder / "clip.mkv").write_text(
            "ffconcat version 1.0\nfile /etc/passwd\n", encoding="utf-8"
        )
        first.seal(folder)
        self.station.turn()
        self.assertEqual(self.status("text")["state"], "failed")


if __name__ == "__main__":
    main()

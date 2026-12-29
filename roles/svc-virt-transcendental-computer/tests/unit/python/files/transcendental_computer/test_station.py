import json
import os
from unittest import main, mock

from transcendental_computer.machine import maker
from transcendental_computer.machine.box import ComputerFault, OrderFailed

from ._case import MINUTE, StationCase, deep_folder


class TestOrder(StationCase):
    def setUp(self):
        super().setUp()
        self.pi = self.sender("pi")

    def test_an_order_becomes_a_result_with_report_log_and_sums(self):
        self.put(self.pi, "one")
        self.work()
        self.assertEqual(
            self.boxes,
            [
                ("one", "piece", 0, 500),
                ("one", "piece", 500, 500),
                ("one", "piece", 1000, 200),
                ("one", "make"),
            ],
        )
        self.assertEqual(
            self.names(self.pi, "one"),
            {"DONE", "SHA256SUMS", "film.mp4", "log.txt", "report.json", "status.json"},
        )
        report = self.report(self.pi, "one")
        self.assertEqual(
            (report["kind"], report["graphics_card"], report["values"]["pictures"]),
            ("film", False, 1200),
        )
        self.assertEqual(
            (
                self.status(self.pi, "one")["state"],
                self.status(self.pi, "one")["percent"],
            ),
            ("done", 100),
        )
        self.assertEqual(
            list((self.settings.work / "pi/one").iterdir()),
            [self.settings.work / "pi/one/note.json"],
        )

    def test_an_order_without_ready_is_left_alone(self):
        (self.put(self.pi, "one") / "READY").unlink()
        self.work()
        self.assertEqual(
            (self.boxes, self.answer(self.pi, "one").exists()), ([], False)
        )

    def test_an_order_with_an_answer_is_never_worked_on_again(self):
        for name, ending in (("good", "DONE"), ("bad", "FAILED")):
            self.put(self.pi, name)
            self.answer(self.pi, name).mkdir()
            (self.answer(self.pi, name) / ending).touch()
        self.work()
        self.assertEqual(self.boxes, [])

    def test_the_same_order_sent_twice_is_worked_on_once(self):
        folder = self.put(self.pi, "one")
        self.work()
        result, worked = (
            (self.answer(self.pi, "one") / "report.json").read_text("utf-8"),
            len(self.boxes),
        )
        (folder / "READY").unlink()
        self.work()
        (folder / "READY").touch()
        self.start()
        self.work()
        self.assertEqual(len(self.boxes), worked)
        self.assertEqual(
            (self.answer(self.pi, "one") / "report.json").read_text("utf-8"), result
        )

    def test_an_order_that_is_not_complete_waits_and_goes_on_when_it_is(self):
        page = self.put(self.pi, "one") / "index.html"
        for change in (
            page.unlink,
            lambda: page.write_text("half", "utf-8"),
            lambda: (page.parent / "more").touch(),
        ):
            change()
            self.later += 2
            self.turns(1)
            self.assertEqual(
                (self.status(self.pi, "one")["state"], self.boxes), ("waiting", [])
            )
            self.station.look()
            self.assertIn("not complete", self.status(self.pi, "one")["sentence"])
        (page.parent / "more").unlink()
        page.write_text("page", "utf-8")
        self.later += 2
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def test_an_order_that_never_gets_complete_fails_with_one_sentence(self):
        (self.put(self.pi, "one") / "index.html").unlink()
        self.turns(1)
        self.later = self.settings.incomplete_seconds + MINUTE
        self.turns(1)
        self.assertRegex(
            (self.answer(self.pi, "one") / "FAILED").read_text("utf-8"),
            r"^[^\n]*never got complete[^\n]*\n$",
        )

    def test_a_wrong_value_fails_before_a_box_starts(self):
        wrong = {
            "kind": {"kind": "shell"},
            "color": {"color": "red"},
            "width": {"width": 99999},
            "page": {"page": "../../etc/passwd"},
        }
        for name, change in wrong.items():
            self.put(self.pi, name, **change)
        self.work()
        for name in wrong:
            with self.subTest(name):
                self.assertRegex(
                    (self.answer(self.pi, name) / "FAILED").read_text("utf-8"),
                    rf"^[^\n]*{name}[^\n]*\n$",
                )
        self.assertEqual(self.boxes, [])

    def test_the_status_names_place_reason_progress_and_day(self):
        self.put(self.pi, "one")
        self.put(self.pi, "two")
        seen = []
        self.during = lambda _: (
            self.station.look(),
            seen.append((self.status(self.pi, "one"), self.status(self.pi, "two"))),
        )
        self.busy = "only 3 % of the memory are free"
        self.work()
        self.station.look()
        waiting = self.status(self.pi, "one")
        self.assertEqual((waiting["state"], waiting["place"]), ("waiting", 1))
        self.assertIn("memory", waiting["sentence"])
        self.busy = ""
        self.turns(1)
        self.assertEqual([one["percent"] for one, _ in seen], [0, 33, 66, 100])
        self.assertEqual({one["state"] for one, _ in seen}, {"running"})
        self.assertEqual(
            {(two["state"], two["place"], two["sentence"]) for _, two in seen},
            {("waiting", 1, "orders before this one: 1")},
        )
        self.assertRegex(
            self.status(self.pi, "one")["delete_on"], r"^20\d\d-\d\d-\d\d$"
        )
        self.assertRegex(
            self.status(self.pi, "one")["written_at"], r"^20\d\d-\d\d-\d\dT"
        )

    def test_a_waiting_order_is_cancelled(self):
        folder = self.put(self.pi, "one")
        self.busy = "x"
        self.turns(1)
        (folder / "CANCEL").touch()
        self.station.look()
        self.assertEqual(self.status(self.pi, "one")["state"], "cancelled")
        self.assertIn("FAILED", self.names(self.pi, "one"))

    def test_an_order_is_cancelled_while_its_result_is_handed_over(self):
        folder = self.put(self.pi, "one")
        self.during = lambda words: (
            (folder / "CANCEL").touch() if words[0] == "make" else None
        )
        self.station.pulse = lambda: self.station.look() or self.station.cancelled
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "cancelled")
        self.assertNotIn("DONE", self.names(self.pi, "one"))

    def test_orders_and_results_are_deleted_on_the_named_day(self):
        folder = self.put(self.pi, "one")
        self.work()
        day = self.status(self.pi, "one")["delete_on"]
        note = self.station.book.notes["pi", "one"]
        self.station.look()
        self.assertTrue(folder.exists())
        self.assertEqual(note.delete_on, day)
        note.delete_on = "2000-01-01"
        self.station.look()
        self.assertFalse(folder.exists() or self.answer(self.pi, "one").exists())
        self.assertEqual(self.station.book.notes, {})

    def test_a_fault_of_the_computer_is_never_blamed_on_the_order(self):
        self.put(self.pi, "one")
        for fault in (
            ComputerFault("no image"),
            OSError(28, "No space left on device"),
        ):
            with self.subTest(fault):
                self.during = mock.Mock(side_effect=fault)
                self.later += self.settings.fault_seconds + 1
                self.turns(1)
                self.station.look()
                self.assertEqual(self.status(self.pi, "one")["state"], "waiting")
                self.assertNotIn("FAILED", self.names(self.pi, "one"))
        self.during, self.later = (
            lambda _: None,
            self.later + self.settings.fault_seconds + 1,
        )
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def test_an_interrupted_film_goes_on_after_its_last_piece(self):
        self.put(self.pi, "one")
        self.during = lambda words: (
            (_ for _ in ()).throw(SystemExit) if words[1:2] == (1000,) else None
        )
        with self.assertRaises(SystemExit):
            self.work()
        self.during = lambda _: None
        self.start()
        self.work()
        self.assertEqual(
            [words[1:3] for words in self.boxes],
            [("piece", 0), ("piece", 500), ("piece", 1000), ("piece", 1000), ("make",)],
        )

    def test_a_changed_order_starts_from_the_beginning(self):
        folder = self.put(self.pi, "one")
        self.during = lambda words: (
            setattr(self, "busy", "hot") if words[0] == "piece" else None
        )
        self.work()
        (folder / "SHA256SUMS").write_text(
            (folder / "SHA256SUMS").read_text("utf-8").replace("  index", " *index"),
            "utf-8",
        )
        self.during, self.busy = lambda _: None, ""
        self.work()
        self.assertEqual([words[1:3] for words in self.boxes].count(("piece", 0)), 2)

    def test_a_card_that_fails_gives_the_work_to_the_processor(self):
        self.put(self.pi, "one")
        self.card = True
        cards = []
        good = self.box

        def box(box, *words):
            cards.append(box.card)
            if box.card:
                raise OrderFailed("no card for the page")
            good(box, *words)

        self.box = box
        self.work()
        self.assertEqual(cards, [True, False, False, False, False])
        report = self.report(self.pi, "one")
        self.assertFalse(report["graphics_card"])
        self.assertEqual(report["graphics_card_fault"], "no card for the page")

    def test_a_card_that_did_all_the_work_has_no_fault(self):
        self.put(self.pi, "one")
        self.card = True
        self.work()
        report = self.report(self.pi, "one")
        self.assertEqual(
            (report["graphics_card"], report["graphics_card_fault"]), (True, "")
        )

    def test_a_fault_of_the_computer_tells_the_sender_no_place_on_it(self):
        self.put(self.pi, "one")
        self.card, good = True, self.box

        def box(box, *words):
            if box.card:
                raise ComputerFault(f"no such file: {self.settings.work}")
            good(box, *words)

        self.box = box
        self.work()
        report = (self.answer(self.pi, "one") / "report.json").read_text("utf-8")
        self.assertIn(maker.CARD_FAULT, report)
        self.assertNotIn(str(self.settings.work), report)

    def test_a_changed_order_gets_the_card_again_and_no_old_fault(self):
        folder = self.put(self.pi, "one")
        self.card, self.during = True, lambda _: setattr(self, "busy", "hot")
        good, faults = self.box, [OrderFailed("no card for the page")]

        def box(box, *words):
            if faults:
                raise faults.pop()
            good(box, *words)

        self.box = box
        self.work()
        sums = folder / "SHA256SUMS"
        sums.write_text(sums.read_text("utf-8").replace("  index", " *index"), "utf-8")
        self.during, self.busy = lambda _: None, ""
        self.work()
        report = self.report(self.pi, "one")
        self.assertEqual(
            (report["graphics_card"], report["graphics_card_fault"]), (True, "")
        )

    def test_a_note_of_an_older_version_is_still_read(self):
        self.put(self.pi, "one")
        self.station.look()
        path = self.settings.work / "pi/one/note.json"
        note = json.loads(path.read_text("utf-8"))
        del note["card_fault"]
        path.write_text(json.dumps(note), encoding="utf-8")
        self.start()
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def test_the_list_for_the_sender_comes_from_the_descriptions_that_check(self):
        self.station.look()
        offer = json.loads((self.pi.folder / "kinds.json").read_text("utf-8"))
        self.assertEqual(set(offer["kinds"]), {"film", "video"})
        width = offer["kinds"]["film"]["fields"]["width"]["most"]
        self.put(self.pi, "inside", width=width)
        self.put(self.pi, "outside", width=width + 2)
        self.work()
        self.assertEqual(
            [self.status(self.pi, name)["state"] for name in ("inside", "outside")],
            ["done", "failed"],
        )

    def test_a_file_that_grows_while_it_is_copied_is_not_taken(self):
        page = self.put(self.pi, "one") / "index.html"
        true_take = maker.take

        def take(*words):
            page.write_text("page and more", encoding="utf-8")
            true_take(*words)

        self.patch(maker, "take", take)
        self.turns(1)
        self.station.look()
        self.assertEqual(self.boxes, [])
        self.assertIn("still grows", self.status(self.pi, "one")["sentence"])

    def test_the_status_is_not_written_while_a_result_is_handed_over(self):
        self.put(self.pi, "one")
        shares = iter(range(100))
        self.station.maker.percent = lambda: next(shares)
        self.station.pulse = lambda: self.station.look() or self.station.cancelled
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")

    def test_the_same_files_brought_again_keep_the_finished_pieces(self):
        folder = self.put(self.pi, "one")
        self.during = lambda words: (
            setattr(self, "busy", "hot") if words[0] == "piece" else None
        )
        self.work()
        for name in ("SHA256SUMS", "READY"):
            os.utime(folder / name, (1, 1))
        self.during, self.busy = lambda _: None, ""
        self.work()
        self.assertEqual([words[1:3] for words in self.boxes].count(("piece", 0)), 1)

    def test_all_pieces_together_have_one_limit(self):
        def grow(_words):
            self.station.maker.parcel.size += 2 * 10**9

        self.put(self.pi, "one")
        self.kinds["film"].limits["output_gigabytes"] = 3
        self.during = grow
        self.work()
        self.assertEqual(len(self.boxes), 2)
        sentence = self.status(self.pi, "one")["sentence"]
        self.assertRegex(sentence, "larger than 3 GB")

    def test_an_order_of_any_depth_is_deleted(self):
        folder = self.put(self.pi, "one")
        deep_folder(folder, 1500)
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "failed")
        self.station.book.notes["pi", "one"].delete_on = "2000-01-01"
        self.station.look()
        self.assertFalse(folder.exists())

    def test_a_file_too_many_for_a_moment_does_not_cost_the_finished_pieces(self):
        folder = self.put(self.pi, "one")
        self.during = lambda _: setattr(self, "busy", "hot")
        self.work()
        self.later, self.busy = self.settings.incomplete_seconds + MINUTE, ""
        (folder / ".index.html.tmp").touch()
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "waiting")
        (folder / ".index.html.tmp").unlink()
        self.later += MINUTE
        self.during = lambda _: None
        self.work()
        self.assertEqual(self.status(self.pi, "one")["state"], "done")
        self.assertEqual([words[1:3] for words in self.boxes].count(("piece", 0)), 1)


if __name__ == "__main__":
    main()

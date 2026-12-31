import dataclasses
import json
from unittest import main

from .._case import PROBE, BoxCase, boxes, docker


class TestBox(BoxCase):
    kinds = PROBE

    def probe(self, does):
        self.put(does, {"kind": "probe", "does": does})
        seconds = self.timed_turn()
        self.assertEqual(boxes(), [])
        return seconds

    def seen(self, name):
        return json.loads((self.answer(name) / "seen.json").read_text("utf-8"))

    def failed(self, name, word):
        self.assertEqual(self.status(name)["state"], "failed")
        self.assertRegex(
            (self.answer(name) / "FAILED").read_text("utf-8"),
            rf"^[^\n]*{word}[^\n]*\n$",
        )
        self.assertFalse((self.answer(name) / "DONE").exists())
        self.assertTrue((self.answer(name) / "log.txt").exists())

    def test_a_good_box_finds_nothing_but_its_order(self):
        self.probe("look")
        seen = self.seen("look")
        self.assertEqual(seen["network"], ["lo"])
        self.assertEqual(
            (seen["reaches"], seen["writable"], seen["socket"]), ([], [], False)
        )
        self.assertEqual(seen["order"], ["SHA256SUMS", "order.json"])
        self.assertEqual(
            (seen["rights"], seen["no_new_rights"], seen["user"]),
            ("0" * 32, "1", 65534),
        )
        self.assertTrue((self.answer("look") / "DONE").exists())

    def test_a_box_that_fails_leaves_its_last_line_and_its_log(self):
        self.probe("fail")
        self.failed("fail", "the probe fails")
        self.assertIn(
            "the probe fails", (self.answer("fail") / "log.txt").read_text("utf-8")
        )

    def test_a_box_cannot_say_that_it_is_done(self):
        self.probe("done")
        self.failed("done", "none of its results")

    def test_a_box_that_ignores_the_stop_signal_is_killed(self):
        self.station.maker.kinds["probe"].limits["run_minutes"] = 3 / 60
        self.addCleanup(self.station.maker.kinds["probe"].limits.update, run_minutes=1)
        self.assertLess(self.probe("hang"), 3 + 3 + 6)
        self.failed("hang", "in the time it has")

    def test_a_running_box_is_cancelled(self):
        folder = self.sender.folder / "orders/hang"
        self.later(2, lambda: (folder / "CANCEL").touch())
        self.assertLess(self.probe("hang"), 15)
        self.assertEqual(self.status("hang")["state"], "cancelled")

    def test_memory_processes_and_output_are_limited(self):
        self.probe("eat")
        self.failed("eat", "1 GB of memory")
        self.probe("flood")
        self.failed("flood", "larger than 1 GB")
        self.probe("fork")
        self.assertLess(self.seen("fork")["made"], 40)

    def test_the_processors_are_limited(self):
        self.probe("spin")
        self.assertLess(self.seen("spin")["processors"], 1.5)

    def test_the_log_is_cut(self):
        self.probe("chatter")
        self.assertEqual(
            (self.answer("chatter") / "log.txt").stat().st_size, self.settings.log_bytes
        )
        self.assertEqual(self.status("chatter")["state"], "done")

    def test_a_missing_image_leaves_the_order_waiting(self):
        kind = self.known["probe"]
        self.station.maker.kinds = {
            "probe": dataclasses.replace(kind, name="not-there")
        }
        self.probe("look")
        self.station.look()
        self.assertEqual(self.status("look")["state"], "waiting")
        self.assertIn("the big computer has a fault", self.status("look")["sentence"])

    def test_a_card_that_docker_cannot_give_leaves_the_work_to_the_processor(self):
        if (
            docker(
                "run",
                "--rm",
                "--gpus=all",
                "--entrypoint=true",
                self.known["probe"].image,
            ).returncode
            == 0
        ):
            self.skipTest("this computer has a graphics card")
        self.card = True
        self.probe("look")
        report = json.loads((self.answer("look") / "report.json").read_text("utf-8"))
        self.assertFalse(report["graphics_card"])

    def test_a_hot_computer_lets_the_box_stand_still(self):
        self.hot, held = True, []
        self.later(
            2,
            lambda: held.extend(
                docker("ps", "--filter", "status=paused", "--quiet").stdout.split()
            ),
        )
        self.later(4, lambda: setattr(self, "hot", False))
        self.assertGreater(self.probe("chatter"), 3.5)
        self.assertEqual((len(held), self.status("chatter")["state"]), (1, "done"))
        report = json.loads((self.answer("chatter") / "report.json").read_text("utf-8"))
        self.assertLess(report["seconds_of_work"], 3)

    def test_a_silent_box_goes_when_the_program_is_stopped(self):
        self.stop_with(1)
        with self.assertRaises(SystemExit):
            self.probe("hang")
        self.assertEqual(boxes(), [])

    def stop_with(self, many):
        """
        Args:
            many: boxes that must work before the program is stopped.
        """
        true_tend = self.station.tend

        def tend(seconds):
            if len(boxes()) == many:
                raise SystemExit
            true_tend(seconds)

        self.station.tend = tend

    def two(self, *names):
        """
        Args:
            names: of two orders, each says what its box does. Both work at the same time.
        """
        self.places = 2
        for name in names:
            self.put(name, {"kind": "probe", "does": name})
        self.station.turn()

    def cancel(self, name):
        (self.sender.folder / "orders" / name / "CANCEL").touch()

    def test_a_box_that_fails_leaves_the_one_beside_it_working(self):
        self.two("fail", "hang")
        self.failed("fail", "the probe fails")
        self.assertEqual(self.status("hang")["state"], "running")
        self.assertEqual(len(boxes()), 1)
        self.cancel("hang")
        self.station.turn()
        self.assertEqual(self.status("hang")["state"], "cancelled")
        self.assertEqual(boxes(), [])

    def test_a_box_that_works_gets_the_cores_that_become_free(self):
        self.cores = 1
        self.two("hang", "look")
        self.assertEqual(self.status("look")["state"], "done")
        given = []
        for self.cores in (1, 0.25):
            self.station.tend(0)
            seen = docker("inspect", "--format={{.HostConfig.NanoCpus}}", *boxes())
            given.append(int(seen.stdout) / 10**9)
        self.assertEqual(given, [1, 0.25])
        self.cancel("hang")
        self.station.turn()
        self.assertEqual(boxes(), [])

    def test_the_kernel_says_how_much_memory_a_box_has(self):
        self.two("hang", "look")
        self.assertGreater(self.station.works.runs[0].box.held(), 0)
        self.cancel("hang")
        self.station.turn()
        self.assertEqual(boxes(), [])

    def test_a_stop_leaves_none_of_two_boxes(self):
        self.stop_with(2)
        with self.assertRaises(SystemExit):
            self.two("hang", "spin")
        self.assertEqual(boxes(), [])


if __name__ == "__main__":
    main()

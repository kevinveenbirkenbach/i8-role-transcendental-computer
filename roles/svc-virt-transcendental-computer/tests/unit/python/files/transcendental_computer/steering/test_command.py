import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from unittest import TestCase, main, mock

from transcendental_computer import settings_text
from transcendental_computer.settings import load
from transcendental_computer.steering import command
from transcendental_computer.steering.limits import HARDEST

from .._case import FILES
from ._case import Steered

SIGNED = ("--by", "Ada", "--signature", "6a624711")


class CommandCase(Steered, TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = Path(place.name).resolve()
        self.work = self.home / "state/work"
        self.work.mkdir(parents=True)
        self.write_settings()
        patch = mock.patch.object(command, "available", lambda: 16)
        patch.start()
        self.addCleanup(patch.stop)

    def value(self, name):
        table, _, key = name.rpartition(".")
        values = tomllib.loads(self.file.read_text("utf-8"))
        return (values[table] if table else values)[key]


class TestSet(CommandCase):
    def test_each_setting_takes_what_its_limits_say_and_nothing_else(self):
        found = self.good("limits")["limits"]
        self.assertGreater(len(found), 15)
        for name, limit in found.items():
            self.assertTrue(limit["about"])
            if "choices" in limit:
                good, wrong = limit["choices"], ["", "true", "1", "Polite"]
            else:
                least, most = limit["least"], limit["most"]
                self.assertTrue(limit["unit"])
                good = [str(least), str(most)]
                wrong = [
                    str(least - 1),
                    str(most + 1),
                    "",
                    "x",
                    "1.5",
                    "1e1",
                    "٣",
                    " 7",
                ]
            for word in good:
                with self.subTest(name, word=word):
                    self.file.write_text(self.shipped, encoding="utf-8")
                    self.good("set", name, word)
                    load(self.etc)
                    shown = self.good("limits")["limits"][name]["value"]
                    self.assertEqual(str(shown), word)
            self.file.write_text(self.shipped, encoding="utf-8")
            for word in wrong:
                with self.subTest(name, word=word):
                    self.assertIn(name, self.refused("set", name, word))

    def test_only_the_line_of_the_setting_changes(self):
        text = "# mine\n" + self.shipped.replace("at_once = 4", "at_once = 4 # few")
        self.file.write_text(text, encoding="utf-8")
        self.good("set", "boxes.at_once", "2")
        self.good("set", "mode", "always")
        self.assertEqual(
            self.file.read_text("utf-8"),
            text.replace("at_once = 4", "at_once = 2").replace("polite", "always", 1),
        )

    def test_the_hard_heat_limit_only_goes_down(self):
        self.assertEqual(self.value("stop_degrees"), HARDEST)
        self.assertIn("97", self.refused("set", "stop_degrees", str(HARDEST + 1)))
        self.good("set", "stop_degrees", "90")
        self.assertIn("89", self.refused("set", "go_on_degrees", "90"))
        self.good("set", "stop_degrees", str(HARDEST))

    def test_what_belongs_to_the_owner_alone_is_no_setting_for_the_hub(self):
        for name in (
            "folder",
            "keep_days",
            "sender.gigabytes",
            "order.files",
            "boxes",
            "always.card_percent",
            "rest.pause = true\nmode",
            "",
        ):
            with self.subTest(name):
                self.assertIn("no setting", self.refused("set", name, "1"))

    def test_a_damaged_file_is_neither_used_nor_overwritten(self):
        for text in (self.shipped[:200], "mode = ", "color = 3\n" + self.shipped):
            self.file.write_text(text, encoding="utf-8")
            with self.subTest(text[-20:]):
                self.refused("set", "boxes.at_once", "2")
                self.refused("limits")
        self.assertEqual(self.log(), [])
        self.file.write_bytes(b"# \xff\n" + self.shipped.encode())
        self.assertIn("UTF-8", self.refused("set", "boxes.at_once", "2"))
        self.refused("limits")

    def test_changes_at_the_same_time_lose_none(self):
        names = [
            (f"{mode}.{each}", str(number))
            for number, (mode, each) in enumerate(
                (
                    ("polite", "memory_percent"),
                    ("polite", "disk_gigabytes"),
                    ("polite", "card_percent"),
                    ("polite", "swap_percent"),
                    ("always", "memory_percent"),
                    ("always", "disk_gigabytes"),
                    ("always", "free_cores"),
                    ("polite", "free_cores"),
                ),
                start=2,
            )
        ]
        author = command.Author("Ada", "1")
        with ThreadPoolExecutor(len(names)) as pool:
            list(pool.map(lambda each: command.change(self.etc, *each, author), names))
        self.assertEqual(
            [str(self.value(name)) for name, _ in names], [word for _, word in names]
        )
        self.assertEqual(len(self.log()), len(names))


class TestLog(CommandCase):
    def test_each_change_is_written_down_with_time_author_and_signature(self):
        before = datetime.now(UTC).replace(microsecond=0)
        for account in ({"SUDO_USER": "hub"}, {}):
            with mock.patch.dict(os.environ, account, clear=True):
                self.good("set", "boxes.at_once", *("2", *SIGNED) if account else "3")
        one, two = self.log()
        self.assertGreaterEqual(datetime.fromisoformat(one.pop("at")), before)
        two.pop("at")
        self.assertEqual(
            [one, two],
            [
                {
                    "account": "hub",
                    "author": "Ada",
                    "signature": "6a624711",
                    "setting": "boxes.at_once",
                    "before": 4,
                    "after": 2,
                },
                {
                    "account": None,
                    "author": None,
                    "signature": None,
                    "setting": "boxes.at_once",
                    "before": 2,
                    "after": 3,
                },
            ],
        )

    def test_what_changes_nothing_or_is_refused_leaves_no_line(self):
        self.good("set", "boxes.at_once", "4", *SIGNED)
        self.refused("set", "boxes.at_once", "400", *SIGNED)
        self.assertEqual(self.log(), [])

    def test_an_author_without_a_signature_and_a_wrong_one_are_refused(self):
        change = ("set", "boxes.at_once", "2")
        for tail in (
            ("--by", "Ada"),
            ("--signature", "1"),
            ("--signature", "1", "--by", "Ada"),
            ("--by", " ", "--signature", "1"),
            ("--by", "Ada\nBob", "--signature", "1"),
            ("--by", "A" * 81, "--signature", "1"),
            ("--by", "Ada", "--signature", ""),
            ("--by", "Ada", "--signature", "1 2"),
        ):
            with self.subTest(tail):
                self.refused(*change, *tail)
        self.assertEqual(self.log(), [])

    def test_without_the_log_nothing_changes(self):
        (self.work / "steering.log").mkdir()
        self.refused("set", "boxes.at_once", "2", *SIGNED)

    def test_the_log_is_no_link_to_a_file_of_somebody(self):
        (self.home / "mine").touch()
        (self.work / "steering.log").symlink_to(self.home / "mine")
        self.refused("set", "boxes.at_once", "2", *SIGNED)
        self.assertEqual((self.home / "mine").read_bytes(), b"")


class TestWays(CommandCase):
    def test_every_other_word_is_refused(self):
        for words in (
            (),
            ("add", "pi", "/home/pi"),
            ("serve",),
            ("state", "more"),
            ("limits", *SIGNED),
            ("set", "boxes.at_once"),
            ("set", "boxes.at_once", "2", "3"),
            ("order", "start", "pi/one"),
            ("order", "pause"),
        ):
            with self.subTest(words):
                self.assertIn("say state", self.refused(*words))
                self.assertEqual(self.steer(*words)[0], 2)

    def test_an_order_that_is_not_there_is_named_and_nothing_is_made(self):
        (self.work / "pi/over").mkdir(parents=True)
        (self.work / "pi/over/note.json").write_text('{"state": "done"}', "utf-8")
        (self.home / "state/note.json").write_text('{"state": "waiting"}', "utf-8")
        before = sorted(self.home.rglob("*"))
        for place in (
            "pi/one",
            "pi",
            "/",
            "../x",
            "pi/..",
            "../..",
            "pi/over/..",
            "x/pi/over",
        ):
            with self.subTest(place):
                self.assertIn("no order", self.refused("order", "cancel", place))
        self.assertIn("over already", self.refused("order", "cancel", "pi/over"))
        self.assertEqual(sorted(self.home.rglob("*")), before)

    def test_no_way_leads_out_of_the_orders_of_the_named_sender(self):
        for folder in ("work/zero/x", "else", "work/pi"):
            (self.home / "state" / folder).mkdir(parents=True, exist_ok=True)
            note = self.home / "state" / folder / "note.json"
            note.write_text('{"state": "waiting"}', encoding="utf-8")
        for place in ("pi/../zero/x", "../else", "./pi", f"pi/{self.home}/state/else"):
            with self.subTest(place):
                self.assertIn("no order", self.refused("order", "cancel", place))
        self.assertEqual(list(self.home.rglob("wish.json")), [])

    def test_a_damaged_note_is_refused_with_one_sentence(self):
        (self.work / "pi/one").mkdir(parents=True)
        for text in ("", "[]", "{}"):
            (self.work / "pi/one/note.json").write_text(text, encoding="utf-8")
            with self.subTest(text):
                self.assertIn("damaged", self.refused("order", "go", "pi/one"))
        self.assertEqual(self.log(), [])

    def test_without_the_right_the_answer_says_what_to_do(self):
        error = PermissionError(13, "Permission denied", str(self.file))
        with mock.patch.object(settings_text, "write", side_effect=error):
            self.assertIn("sudo", self.refused("set", "boxes.at_once", "2"))


class TestState(CommandCase):
    def program(self, *words):
        """
        Args:
            words: behind the command.

        Returns:
            What the true program says, started as the installed command starts it.
        """
        way = [sys.executable, "-I", "-B", str(FILES / "python"), str(self.etc)]
        return subprocess.run(
            [*way, "steer", *words], capture_output=True, text=True, check=False
        )

    def everything(self):
        return {
            str(path): (path.lstat().st_mtime_ns, path.lstat().st_size)
            for path in [self.home, *self.home.rglob("*")]
        }

    def test_it_answers_within_a_second_and_writes_nothing(self):
        paper = {"written_at": "2026-01-01T00:00:00.000+00:00", "running": []}
        (self.work / "state.json").write_text(json.dumps(paper), encoding="utf-8")
        before, start = self.everything(), time.monotonic()
        seen = self.program("state")
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual(self.everything(), before)
        answer = json.loads(seen.stdout)
        self.assertEqual((seen.returncode, answer["ok"]), (0, True))
        self.assertGreater(answer["seconds_old"], 1000)

    def test_the_guide_for_the_hub_shows_true_answers(self):
        guide = (FILES.parents[2] / "docs/steering.md").read_text("utf-8")
        blocks = re.findall(r"```json\n(.*?)```", guide, re.DOTALL)
        _, limits, change, refusal = map(json.loads, blocks)
        true = self.good("limits")
        self.assertEqual(limits.keys(), true.keys())
        for name, limit in limits["limits"].items():
            with self.subTest(name):
                self.assertEqual(limit, true["limits"][name])
        self.assertEqual(self.good("set", "boxes.cores", "8"), change)
        sentence = self.refused("set", "boxes.cores", "17")
        self.assertEqual(sentence, refusal["sentence"])

    def test_without_the_program_the_state_is_refused(self):
        self.assertIn("does not run", self.refused("state"))

    def test_a_damaged_state_is_refused_with_one_sentence(self):
        for text in ("", "[]", "{}", '{"written_at": 3}', '{"written_at": "x"}'):
            (self.work / "state.json").write_text(text, encoding="utf-8")
            with self.subTest(text):
                self.assertIn("damaged", self.refused("state"))

    def test_the_command_opens_no_port(self):
        with mock.patch("socket.socket", side_effect=AssertionError):
            self.good("limits")
            self.good("set", "boxes.at_once", "2")


if __name__ == "__main__":
    main()

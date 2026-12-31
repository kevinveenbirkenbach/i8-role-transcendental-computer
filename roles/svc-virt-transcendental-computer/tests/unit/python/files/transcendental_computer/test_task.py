import contextlib
import dataclasses
import io
import json
import shutil
import subprocess
import tarfile
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main, mock

from transcendental_computer import cli, installer
from transcendental_computer.machine import box, maker
from transcendental_computer.orders.kind import (
    KindError,
    Refused,
    orderable,
    read,
    read_all,
)
from transcendental_computer.orders.note import MOST_FALLS
from transcendental_computer.senders import Senders
from transcendental_computer.settings import SettingsError, load
from transcendental_computer.station import NOT_ALLOWED

from ._case import FILES, StationCase
from ._side import SideCase

IMAGE = "registry.example/agents:1.2"
TASK = {"kind": "task", "command": ["sh", "-c", "echo $HOME; ls", "--privileged"]}


def allowed(sender, *kinds):
    return dataclasses.replace(sender, kinds=kinds)


class TaskCase(StationCase):
    def setUp(self):
        super().setUp()
        self.settings = dataclasses.replace(self.settings, task_image=IMAGE)
        self.start()
        self.agent, self.walle = self.sender("agent"), self.sender("walle")
        self.agent = self.senders[0] = allowed(self.agent, "task")

    def free(self):
        return {name for name, kind in self.kinds.items() if not kind.asks_owner}

    def kinds_seen(self, sender):
        path = sender.folder / "kinds.json"
        return json.loads(path.read_text("utf-8"))["kinds"].keys()


class TestPermission(TaskCase):
    def test_only_a_sender_with_the_permission_sees_the_kind(self):
        self.station.look()
        self.assertEqual(self.kinds_seen(self.agent), self.free() | {"task"})
        self.assertEqual(self.kinds_seen(self.walle), self.free())

    def test_only_a_sender_with_the_permission_can_order_it(self):
        self.put(self.agent, "one", TASK)
        self.put(self.walle, "two", TASK)
        self.work()
        self.assertEqual(self.worked(), ["one"])
        self.assertEqual(self.status(self.agent, "one")["state"], "done")
        self.assertEqual(self.status(self.walle, "two")["state"], "failed")
        sentence = self.status(self.walle, "two")["sentence"]
        self.assertEqual(
            sentence, f"kind must be one of {', '.join(sorted(self.free()))}"
        )

    def test_without_an_image_nobody_can_order_it(self):
        self.settings = dataclasses.replace(self.settings, task_image="")
        self.start()
        self.put(self.agent, "one", TASK)
        self.work()
        self.assertEqual(self.kinds_seen(self.agent), self.free())
        self.assertEqual((self.worked(), self.boxes), ([], []))
        self.assertEqual(self.status(self.agent, "one")["state"], "failed")

    def test_a_permission_that_was_taken_away_counts_for_a_waiting_order(self):
        self.put(self.agent, "one", TASK)
        self.station.look()
        self.senders[0] = allowed(self.agent)
        self.work()
        self.assertEqual(self.boxes, [])
        self.assertEqual(self.status(self.agent, "one")["state"], "failed")


class TestEnded(TaskCase):
    def test_a_command_that_ends_its_own_box_is_not_tried_for_ever(self):
        self.box = mock.Mock(side_effect=box.Killed("something else ended the box"))
        self.put(self.agent, "one", TASK)
        states = []
        for _ in range(MOST_FALLS + 1):
            self.turns(1)
            self.station.look()
            states.append(self.status(self.agent, "one")["state"])
            self.later += self.settings.fault_seconds + 1
        self.assertEqual(self.box.call_count, MOST_FALLS)
        self.assertEqual(states[-2:], ["failed"] * 2)
        self.assertEqual(set(states[:-2]), {"waiting"})
        self.assertIn("3 times", self.status(self.agent, "one")["sentence"])

    def test_a_restart_of_docker_is_not_counted(self):
        self.box = mock.Mock(side_effect=box.Interrupted("docker was restarted"))
        self.put(self.agent, "one", TASK)
        for _ in range(MOST_FALLS + 1):
            self.turns(1)
            self.later += self.settings.fault_seconds + 1
        self.assertEqual(self.box.call_count, MOST_FALLS + 1)


class TestTakenAway(SideCase):
    def test_a_running_task_ends_when_its_permission_goes_and_no_other_order(self):
        self.settings = dataclasses.replace(self.settings, task_image=IMAGE)
        self.start()
        self.places = 2
        one, two = self.sender("agent"), self.sender("zero")
        self.senders[0] = allowed(one, "task")
        self.put(one, "one", TASK)
        self.put(two, "two", pictures=10)

        def take_away():
            self.senders[0] = one
            self.station.look()

        self.then(take_away)
        self.work()
        self.assertEqual(self.status(one, "one")["sentence"], NOT_ALLOWED)
        self.assertEqual(self.status(one, "one")["state"], "failed")
        self.assertEqual(self.status(two, "two")["state"], "done")

    def test_no_box_begins_when_the_permission_goes_while_the_order_is_copied(self):
        self.settings = dataclasses.replace(self.settings, task_image=IMAGE)
        self.start()
        agent, true_take = self.sender("agent"), maker.take
        self.senders[0] = allowed(agent, "task")
        self.put(agent, "one", TASK)

        def take(*words):
            self.senders[0] = agent
            self.station.look()
            true_take(*words)

        self.patch(maker, "take", take)
        self.work()
        self.assertEqual(self.boxes, [])
        self.assertEqual(self.status(agent, "one")["state"], "failed")
        self.assertEqual(self.status(agent, "one")["sentence"], NOT_ALLOWED)


class TestCommand(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = Path(place.name).resolve()
        self.etc = self.home / "etc"
        self.etc.mkdir()
        text = (FILES / "settings.toml").read_text("utf-8")
        text = text.replace("/var/lib", str(self.home))
        (self.etc / "settings.toml").write_text(text, encoding="utf-8")
        self.senders = Senders(self.etc, load(self.etc))
        for name in ("agent", "walle"):
            self.add(name)

    def add(self, name):
        (self.home / name).mkdir(exist_ok=True)
        self.senders.add(name, "", str(self.home / name))

    def run_command(self, *words):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = cli.main([str(self.etc), *words])
        return code, said.getvalue()

    def rights(self):
        return {each.name: each.kinds for each in self.senders.all()}

    def test_a_new_sender_has_no_permission(self):
        self.assertEqual(self.rights(), {"agent": (), "walle": ()})

    def test_the_owner_gives_and_takes_the_permission_of_one_sender(self):
        code, said = self.run_command("allow", "agent", "task")
        self.assertEqual(code, 0)
        self.assertIn("name an image", said)
        self.assertEqual(self.rights(), {"agent": ("task",), "walle": ()})
        self.add("agent")
        self.assertEqual(self.rights()["agent"], ("task",))
        self.assertEqual(self.run_command("forbid", "agent", "task")[0], 0)
        self.assertEqual(self.rights(), {"agent": (), "walle": ()})

    def test_a_sender_that_was_removed_does_not_get_it_back(self):
        self.run_command("allow", "agent", "task")
        self.senders.remove("agent")
        self.add("agent")
        self.assertEqual(self.rights()["agent"], ())

    def test_a_permission_taken_away_while_the_sender_is_added_anew_stays_away(self):
        self.run_command("allow", "agent", "task")
        true_keep = self.senders.keep
        forbid = threading.Thread(
            target=self.senders.permit, args=("agent", "task", False)
        )

        def keep(_senders, sender):
            if not forbid.ident:
                forbid.start()
                forbid.join(0.3)
            true_keep(sender)

        with mock.patch.object(Senders, "keep", keep):
            self.add("agent")
            forbid.join(10)
        self.assertEqual(self.rights()["agent"], ())

    def test_nothing_else_can_be_allowed_and_nobody_unknown(self):
        for name, kind in (("agent", "film"), ("agent", "dance"), ("nobody", "task")):
            with self.subTest(name, kind=kind):
                self.assertEqual(self.run_command("allow", name, kind)[0], 1)
        self.assertEqual(self.rights(), {"agent": (), "walle": ()})
        self.assertEqual(len(self.senders.all()), 2)

    def test_the_hub_cannot_give_it(self):
        for words in (
            ("steer", "allow", "agent", "task"),
            ("steer", "set", "task.image", IMAGE),
        ):
            with self.subTest(words):
                self.assertNotEqual(self.run_command(*words)[0], 0)
        self.assertEqual(load(self.etc).task_image, "")

    def test_the_example_waits_for_the_permission(self):
        code, said = self.run_command("try", "task")
        self.assertEqual(code, 1)
        self.assertIn("allow first task", said)
        self.assertEqual(list(self.home.rglob("order.json")), [])

    def test_an_image_is_a_name_and_no_option(self):
        path = self.etc / "settings.toml"
        text = path.read_text("utf-8")
        for image in ("--privileged", "a b", "a\\nb", "-v", "A", "a,b", "a" * 256):
            with self.subTest(image), self.assertRaisesRegex(SettingsError, "image"):
                path.write_text(text.replace('image = ""', f'image = "{image}"'))
                load(self.etc)
        for image in (IMAGE, "debian", f"debian@sha256:{'0' * 64}"):
            path.write_text(text.replace('image = ""', f'image = "{image}"'))
            self.assertEqual(load(self.etc).task_image, image)


class TestWords(TestCase):
    def setUp(self):
        self.task = read_all(FILES / "kinds")["task"]

    def test_the_command_is_a_list_of_words_and_never_a_line(self):
        for command in (
            "ls /",
            [],
            [""],
            ["", "a"],
            ["ls", 1],
            ["ls", None],
            ["ls", ["a"]],
            [["ls"]],
            {"ls": 1},
            ["a\0b"],
            ["\ud800"],
            ["a"] * 101,
            ["a" * 100001],
            ["ä" * 50001],
            True,
        ):
            with self.subTest(str(command)[:30]), self.assertRaises(Refused):
                self.task.check({"command": command}, set())
        for command in (["ls"], ["a", "", "b c", "$x;`id`\n"], ["a"] * 100):
            self.task.check({"command": command}, set())

    def test_a_sender_brings_neither_an_image_nor_an_option(self):
        for name in ("image", "network", "mounts", "entrypoint", "minutes", "sender"):
            with self.subTest(name), self.assertRaisesRegex(Refused, name):
                self.task.check({"command": ["ls"], name: "x"}, set())

    def test_the_words_reach_the_box_unchanged_behind_the_image(self):
        kind = orderable({"task": self.task}, IMAGE, ("task",))["task"]
        words = ["ls", "--privileged", "$(id)", "a b", "", ";"]
        told = kind.told(("make",), {"command": words})
        made = box.Box(kind, False, None, SimpleNamespace(settings=load(FILES)))
        here = Path("/order-of-the-sender")
        line = made.words(box.Task({here: "/order"}, told, 1), "sha256:1")
        before, behind = line[: line.index("sha256:1")], line[line.index("sha256:1") :]
        self.assertEqual(behind[-6:], words)
        self.assertEqual(behind[1:6], ["-c", kind.program, "task", "/order", "/tmp"])
        self.assertLessEqual(set(box.LOCKED), set(before))
        self.assertIn("--entrypoint=/bin/sh", before)
        self.assertEqual(
            [each for each in before if "mount" in each or "volume" in each],
            [f"--mount=type=bind,source={here},target=/order,readonly"],
        )
        self.assertFalse(any(each.startswith("--gpus") for each in line))

    def test_a_wrong_description_is_named(self):
        with tempfile.TemporaryDirectory() as place:
            folder = Path(place) / "task"
            shutil.copytree(FILES / "kinds/task", folder)
            path = folder / "kind.toml"
            good = path.read_text("utf-8")
            for old, new in (
                ("asks_owner = true", 'asks_owner = "yes"'),
                ("card = false", "card = true"),
                ("bytes = 100000", "bytes = 0"),
                ("most = 100", "most = true"),
                ('type = "words"', 'type = "file"\nendings = [".sh"]'),
                ("bytes = 100000", 'bytes = 100000\nwithout = "nothing runs"'),
            ):
                with self.subTest(new), self.assertRaises(KindError):
                    path.write_text(good.replace(old, new, 1), encoding="utf-8")
                    read(folder)
            path.write_text(good, encoding="utf-8")
            self.assertTrue(read(folder).asks_owner)
            (folder / "run.sh").unlink()
            with self.assertRaisesRegex(KindError, "run.sh"):
                read(folder)


class TestImage(TestCase):
    def docker(self, config, returncode):
        """
        Args:
            config: of the image, as docker shows it.
            returncode: of docker.

        Returns:
            Stands in for docker.
        """
        paper = json.dumps([{"Id": "sha256:7", "Config": config}])
        answer = SimpleNamespace(returncode=returncode, stdout=paper, stderr="no")
        return mock.patch.object(box, "docker", return_value=answer)

    def test_the_box_gets_the_image_that_was_looked_at(self):
        for config in (None, {}, {"Volumes": None}, {"Volumes": {}}):
            with self.subTest(config), self.docker(config, returncode=0):
                self.assertEqual(box.own_image(IMAGE), "sha256:7")

    def test_a_box_is_made_from_the_number_and_not_from_the_name(self):
        task = read_all(FILES / "kinds")["task"]
        kind = orderable({"task": task}, IMAGE, ("task",))["task"]
        made = box.Box(kind, False, None, SimpleNamespace(settings=load(FILES)))
        calls = []

        def docker(*words):
            calls.append(words)
            paper = json.dumps([{"Id": "sha256:7", "Config": {}}])
            code = int(words[0] == "create")
            return SimpleNamespace(returncode=code, stdout=paper, stderr="no")

        with (
            mock.patch.object(box, "docker", docker),
            self.assertRaisesRegex(box.ComputerFault, "was not made"),
        ):
            made.run(box.Task({}, ("-c",), 1), None, None)
        self.assertEqual(calls[0], ("image", "inspect", IMAGE))
        self.assertIn("sha256:7", calls[1])
        self.assertNotIn(IMAGE, calls[1])

    def test_an_image_with_folders_that_nothing_limits_is_not_used(self):
        with (
            self.docker({"Volumes": {"/data": {}}}, returncode=0),
            self.assertRaisesRegex(box.ComputerFault, "VOLUME"),
        ):
            box.own_image(IMAGE)

    def test_a_missing_image_is_a_fault_of_the_computer(self):
        with (
            self.docker(None, returncode=1),
            self.assertRaisesRegex(box.ComputerFault, "docker pull"),
        ):
            box.own_image(IMAGE)

    def test_the_installer_never_makes_or_removes_the_image_of_the_owner(self):
        made = {each.name for each in installer.with_own_image(FILES / "kinds")}
        kinds = read_all(FILES / "kinds")
        asking = {name for name, kind in kinds.items() if kind.asks_owner}
        self.assertIn("task", asking)
        self.assertEqual(made, kinds.keys() - asking)


class TestProgram(TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.home = Path(place.name).resolve()
        self.order, self.room = self.home / "order", self.home / "room"
        shutil.copytree(FILES / "kinds/task/example", self.order)
        self.room.mkdir()
        self.task = read_all(FILES / "kinds")["task"]

    def start(self, *command):
        """
        Args:
            command: of an order.

        Returns:
            How it ended.
        """
        words = ["sh", "-c", self.task.program, "task", self.order, self.room]
        return subprocess.run([*words, *command], capture_output=True, check=False)

    def files(self, seen):
        """
        Args:
            seen: how the program ended.

        Returns:
            What came back, read as this program reads it.
        """
        self.assertEqual(seen.returncode, 0, seen.stderr[-300:])
        parcel = box.Parcel(
            self.home, lambda name: self.task.takes(name, piece=False), 10**9, 1
        )
        parcel.feed(seen.stdout)
        parcel.close()
        self.assertTrue(parcel.whole())
        with tarfile.open(self.home / "result.tar") as archive:
            return {
                each.name: archive.extractfile(each).read()
                for each in archive.getmembers()
                if each.isfile()
            }

    def test_what_the_command_leaves_in_the_folder_comes_back(self):
        paper = json.loads((self.order / "order.json").read_text("utf-8"))
        files = self.files(self.start(*paper["command"]))
        self.assertEqual(
            {name: data.strip() for name, data in files.items()}, {"./count.txt": b"7"}
        )

    def test_each_word_arrives_as_it_was_written(self):
        words = ["a b", "$HOME", "`id`", ";", "", "*", "-n", "ä\n"]
        write = 'printf "%s\\0" "$@" >"$RESULT/words"'
        files = self.files(self.start("sh", "-c", write, "sh", *words))
        self.assertEqual(files["./words"].decode().split("\0")[:-1], words)

    def test_what_the_command_says_goes_to_the_log_and_not_into_the_result(self):
        seen = self.start("printf", "result.tar 3\\nabc")
        self.assertIn(b"result.tar 3\nabc", seen.stderr)
        self.assertEqual(self.files(seen), {})

    def test_a_command_that_fails_gives_its_code_and_no_result(self):
        for command, code in ((["sh", "-c", "exit 7"], 7), (["not-there"], 127)):
            shutil.rmtree(self.room)
            self.room.mkdir()
            seen = self.start(*command)
            with self.subTest(command):
                self.assertEqual((seen.returncode, seen.stdout), (3, b""))
                last = seen.stderr.decode().splitlines()[-1]
                self.assertEqual(last, f"the command ended with the code {code}")

    def test_a_locked_folder_does_not_cost_the_result(self):
        lock = 'mkdir a; touch a/b; chmod 500 a; echo 7 >"$RESULT/c"'
        files = self.files(self.start("sh", "-c", lock))
        self.assertEqual(files, {"./c": b"7\n"})
        self.assertFalse((self.room / "task").exists())

    def test_the_order_itself_stays_as_it_was(self):
        before = {each: each.read_bytes() for each in self.order.iterdir()}
        self.files(self.start("sh", "-c", "rm *; touch x; mkdir y"))
        after = {each: each.read_bytes() for each in self.order.iterdir()}
        self.assertEqual(after, before)


if __name__ == "__main__":
    main()

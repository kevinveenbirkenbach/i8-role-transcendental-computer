import dataclasses
import json
import shutil
import tarfile
from pathlib import Path
from unittest import main

from transcendental_computer import first
from transcendental_computer.orders.kind import read

from ._case import FILES, PROBE, BoxCase, boxes, docker

REACH = Path(__file__).parent / "reach.py"
SHELL = ("sh", "-c")


class TestTask(BoxCase):
    kinds = PROBE

    def setUp(self):
        self.known = self.known | {"task": read(FILES / "kinds/task")}
        super().setUp()
        self.settings = dataclasses.replace(
            self.settings, task_image=self.known["probe"].image
        )
        self.sender = dataclasses.replace(self.sender, kinds=("task",))
        self.start()

    def limit(self, **limits):
        """
        Args:
            limits: of the kind, for this test alone.
        """
        task = self.known["task"]
        limits = task.limits | limits
        self.known["task"] = dataclasses.replace(task, limits=limits)

    def task(self, name, *command, files=()):
        """
        Args:
            name: of the order.
            command: that it runs.
            files: that it brings.

        Returns:
            How many seconds it took.
        """
        folder = self.put(name, {"kind": "task", "command": command})
        for each in files:
            shutil.copy(each, folder)
        first.seal(folder)
        seconds = self.timed_turn()
        self.assertEqual(boxes(), [])
        return seconds

    def came(self, name, file):
        with tarfile.open(self.answer(name) / "result.tar") as archive:
            return archive.extractfile(f"./{file}").read()

    def failed(self, name, word):
        self.assertEqual(self.status(name)["state"], "failed")
        self.assertRegex(self.status(name)["sentence"], word)

    def test_a_task_reaches_neither_the_network_nor_docker_nor_others(self):
        other = self.settings.work / "zero/secret/order"
        other.mkdir(parents=True)
        (other / "order.json").write_text("{}", encoding="utf-8")
        shutil.copy(FILES / "settings.toml", self.settings.folder)
        foreign = (
            other / "order.json",
            self.settings.folder / "settings.toml",
            self.settings.work,
            self.sender.folder,
            REACH,
        )
        self.assertTrue(all(each.exists() for each in foreign))
        self.task("reach", "python3", REACH.name, *map(str, foreign), files=[REACH])
        self.assertEqual(self.status("reach")["state"], "done")
        self.assertEqual(
            json.loads(self.came("reach", "seen.json")),
            {
                "network": ["lo"],
                "reaches": [],
                "names": False,
                "doors": [],
                "found": [],
                "foreign": [],
                "orders": ["/order/order.json", "/tmp/task/order.json"],
                "changes_the_order": False,
                "changes_the_image": [],
                "gains": False,
                "rights": "0" * 32,
                "no_new_rights": "1",
                "user": 65534,
            },
        )

    def test_time_memory_processes_and_the_size_of_the_result_are_limited(self):
        self.limit(run_minutes=3 / 60, memory_gigabytes=1, processes=40)
        self.assertLess(self.task("hang", "sleep", "60"), 3 + 3 + 6)
        self.failed("hang", "in the time it has")
        self.limit(run_minutes=1)
        self.task("eat", "python3", "-c", "bytearray(b'x') * (2 << 30)")
        self.failed("eat", "1 GB of memory|code 137")
        self.task("fork", *SHELL, "for i in $(seq 200); do sleep 20 & done")
        self.failed("fork", "ended with the code")
        self.limit(output_gigabytes=1, memory_gigabytes=4)
        self.task("flood", *SHELL, 'head -c 1100000000 /dev/zero >"$RESULT/x"')
        self.failed("flood", "larger than 1 GB")

    def test_the_cores_are_limited(self):
        self.limit(processors=1)
        burn = "for i in 1 2 3 4; do (timeout 2 yes >/dev/null) & done; wait; times"
        self.task("spin", *SHELL, f'({burn}) >"$RESULT/times"')
        last = self.came("spin", "times").decode().split()[2:]
        used = sum(float(each.rstrip("s").split("m")[1]) for each in last)
        self.assertTrue(0.5 < used < 2 * 1.5, used)

    def test_a_task_cannot_say_that_it_is_done(self):
        self.task("done", *SHELL, "printf 'DONE 0\\n' >/proc/1/fd/1; sleep 1")
        self.failed("done", "none of its results")
        self.assertFalse((self.answer("done") / "DONE").exists())

    def test_a_running_task_is_cancelled(self):
        folder = self.sender.folder / "orders/hang"
        self.later(2, lambda: (folder / "CANCEL").touch())
        self.assertLess(self.task("hang", "sleep", "60"), 15)
        self.assertEqual(self.status("hang")["state"], "cancelled")

    def test_an_image_with_folders_of_its_own_is_not_used(self):
        image, place = "transcendental-computer/probe-volume", REACH.with_name("volume")
        made = docker("build", "--quiet", "--tag", image, str(place))
        self.assertEqual(made.returncode, 0, made.stderr)
        self.addCleanup(docker, "image", "rm", image)
        self.settings = dataclasses.replace(self.settings, task_image=image)
        self.start()
        self.task("one", "ls")
        self.station.look()
        self.assertEqual(self.status("one")["state"], "waiting")
        self.assertIn("the big computer has a fault", self.status("one")["sentence"])


if __name__ == "__main__":
    main()

import contextlib
import json
import os
import re
import secrets
import selectors
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from transcendental_computer.orders.order import Cancelled

NAME = "transcendental-computer-box"
USER = "65534:65534"
LOCKED = (
    "--init",
    f"--label={NAME}",
    "--network=none",
    "--read-only",
    "--cap-drop=ALL",
    "--security-opt=no-new-privileges",
    f"--user={USER}",
    "--cpu-shares=128",
    "--log-driver=none",
    "--pull=never",
    "--restart=no",
)
BLOCK, MOST_HEAD, GIBIBYTE = 1 << 20, 200, 2**30
GROUPS = Path("/sys/fs/cgroup")
PLACES = ("system.slice/docker-{}.scope", "docker/{}")
HELD = re.compile(r"^(?:anon|shmem) (\d+)$", re.MULTILINE)
OUT, SAID, PROGRESS = "out", "said", "progress"
KILLED = (137, 143)
LATE = "the work was not done in the time it has"


class OrderFailed(Exception):
    pass


class OutOfTime(OrderFailed):
    pass


class ComputerFault(Exception):
    pass


class Interrupted(ComputerFault):
    pass


class Killed(Interrupted):
    pass


class BadOutput(Exception):
    pass


def docker(*words):
    """
    Args:
        words: for the docker program.

    Returns:
        What came back, its exit code included.
    """
    try:
        return subprocess.run(
            ["docker", *words],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
        )
    except OSError as error:
        raise Interrupted(f"docker does not start: {error}") from error


def clear():
    """Returns: nothing; after this no box of this program is left, also none of an earlier run of it."""
    found = docker("ps", "--all", "--quiet", f"--filter=label={NAME}").stdout.split()
    if found:
        docker("rm", "--force", *found)


def broken(sentence):
    """
    Args:
        sentence: what docker could not do.

    Returns:
        The fault of this computer. When docker itself is away, the work was only interrupted.
    """
    away = docker("version").returncode
    return (Interrupted if away else ComputerFault)(sentence)


def own_image(name):
    """
    Args:
        name: of the image the owner chose for commands of a sender.

    Returns:
        Its number, so that the box gets exactly the image that was looked at.
    """
    seen = docker("image", "inspect", name)
    if seen.returncode:
        raise broken(
            f"the image {name} is not on this computer, fetch it with docker pull: {seen.stderr.strip()[-300:]}"
        )
    image = json.loads(seen.stdout)[0]
    if (image.get("Config") or {}).get("Volumes"):
        raise ComputerFault(
            f"the image {name} brings folders of its own (VOLUME), and nothing limits what a box writes into them. Name another one"
        )
    return image["Id"]


class Parcel:
    def __init__(self, folder, takes, most_bytes, most_files):
        """
        Args:
            folder: on this computer, gets the files that the box sends through its output.
            takes: says whether a file of this name may come.
            most_bytes: how large all files may be together.
            most_files: how many may come.
        """
        self.folder, self.takes = folder, takes
        self.most_bytes, self.most_files = most_bytes, most_files
        self.held, self.left, self.size = b"", 0, 0
        self.files, self.file, self.percent = {}, None, 0
        self.beside = int

    def feed(self, data):
        while data:
            if self.left:
                part, data = data[: self.left], data[self.left :]
                self.file.write(part)
                self.left -= len(part)
                continue
            head, line, data = data.partition(b"\n")
            self.held += head
            if len(self.held) > MOST_HEAD:
                raise BadOutput("the box sent something that is no file")
            if line:
                self.open(self.held.decode("utf-8", "replace"))
                self.held = b""

    def open(self, head):
        name, _, length = head.rpartition(" ")
        number = length.isascii() and length.isdigit()
        if number and name == PROGRESS:
            self.percent = min(100, int(length))
            return
        if not number or not self.takes(name):
            raise BadOutput(f"the box sent {head[:80]!a}, which is none of its results")
        self.left = int(length)
        self.size += self.left
        if self.size + self.beside() > self.most_bytes:
            raise BadOutput(f"the result is larger than {self.most_bytes // 10**9} GB")
        if name not in self.files:
            if len(self.files) >= self.most_files:
                raise BadOutput(f"the result has more than {self.most_files} files")
            self.files[name] = (self.folder / name).open("xb")
        self.file = self.files[name]

    def close(self):
        for file in self.files.values():
            file.close()

    def whole(self):
        return bool(self.files) and not self.left and not self.held


class Log:
    def __init__(self, path, most):
        """
        Args:
            path: of the file that keeps what the box says.
            most: how many bytes it may have.
        """
        self.path, self.most, self.last = path, most, b""

    def add(self, data):
        self.last = (self.last + data)[-4000:]
        there = self.path.stat().st_size if self.path.exists() else 0
        if there < self.most:
            with self.path.open("ab") as file:
                file.write(data[: self.most - there])

    def last_line(self):
        """Returns: the last line that says something, without signs that could steer a terminal."""
        for line in reversed(self.last.decode("utf-8", "replace").splitlines()):
            clean = "".join(sign if sign.isprintable() else " " for sign in line)
            if clean.strip():
                return " ".join(clean.split())[:300]
        return ""


@dataclass(frozen=True)
class Task:
    mounts: dict
    words: tuple
    seconds: float


class Box:
    def __init__(self, kind, card, log, computer):
        """
        Args:
            kind: of work.
            card: whether the box gets the graphics card.
            log: keeps what the box says.
            computer: says how long the box has for a friendly end.
        """
        self.kind, self.card, self.log = kind, card, log
        self.name = self.number = f"{NAME}-{secrets.token_hex(6)}"
        self.grace = computer.settings.grace_seconds
        self.cores = kind.limits["processors"]
        self.client, self.parcel, self.ready, self.open = None, None, None, set()
        self.reason, self.fault, self.end, self.hard = None, None, 0, None
        self.still, self.stood, self.ended = 0, 0, None
        self.counted = None

    def words(self, task, image):
        """
        Args:
            task: folders on this computer and where the box finds them, only to read, and what it is told.
            image: from which the box is made.

        Returns:
            Everything docker needs to make the box.
        """
        limits = self.kind.limits
        memory, scratch = (
            f"{limits['memory_gigabytes']}g",
            f"{limits['scratch_gigabytes']}g",
        )
        return [
            *LOCKED,
            f"--name={self.name}",
            f"--memory={memory}",
            f"--memory-swap={memory}",
            f"--cpus={self.cores}",
            f"--pids-limit={limits['processes']}",
            f"--tmpfs=/tmp:rw,nosuid,nodev,size={scratch},mode=1777",
            f"--shm-size={scratch}",
            f"--env=CARD={'yes' if self.card else 'no'}",
            *(["--gpus=all"] if self.card else []),
            *(
                f"--mount=type=bind,source={here},target={there},readonly"
                for here, there in task.mounts.items()
            ),
            *(["--entrypoint=/bin/sh", "--workdir=/"] if self.kind.asks_owner else []),
            image,
            *map(str, task.words),
        ]

    def run(self, task, parcel, ready):
        """
        Args:
            task: what the box sees, what it is told and how many seconds it may run.
            parcel: takes its files.
            ready: hears the output of all boxes, so that none waits for another one.
        """
        self.still, self.stood = 0, 0
        self.parcel, self.ready = parcel, ready
        kind = self.kind
        image = own_image(kind.image) if kind.asks_owner else kind.image
        made = docker("create", *self.words(task, image))
        if made.returncode:
            raise broken(f"the box was not made: {made.stderr.strip()[-300:]}")
        self.number = made.stdout.strip()
        self.counted = time.monotonic()
        self.end = self.counted + task.seconds
        self.client = subprocess.Popen(
            ["docker", "start", "--attach", self.name],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for file, what in ((self.client.stdout, OUT), (self.client.stderr, SAID)):
            ready.register(file, selectors.EVENT_READ, (self, what))
            self.open.add(file)

    @property
    def over(self):
        """Returns: whether nothing more comes from the box."""
        return not self.open

    def held(self):
        """
        Returns:
            How many bytes of memory the box has, files in memory included, or 0 when the kernel does not say it.
        """
        for place in PLACES:
            with contextlib.suppress(OSError):
                path = GROUPS / place.format(self.number) / "memory.stat"
                return sum(map(int, HELD.findall(path.read_text(encoding="utf-8"))))
        return 0

    def wants(self):
        """Returns: how many bytes of memory the box may still take."""
        most = self.kind.limits["memory_gigabytes"] * GIBIBYTE
        return max(0, most - self.held())

    def hear(self, file, what):
        """
        Args:
            file: that has something to read.
            what: whether it brings files or words for the log.
        """
        data = os.read(file.fileno(), BLOCK)
        if not data:
            self.shut(file)
        elif what == SAID:
            self.log.add(data)
        elif self.reason is None:
            try:
                self.parcel.feed(data)
            except BadOutput as error:
                self.reason = error

    def shut(self, file):
        self.open.discard(file)
        self.ready.unregister(file)
        file.close()
        if self.over:
            self.ended = time.monotonic()

    def stop(self, reason):
        """
        Args:
            reason: why the box has to end before its work is done; the first one counts.
        """
        self.reason = self.reason or reason

    def tend(self, hold):
        """
        Args:
            hold: whether the box has to stand still at this moment.
        """
        now = time.monotonic()
        if self.hard is not None:
            if now > self.hard:
                self.force(now)
            return
        self.count(now)
        self.give_back(self.rest(now, hold))
        if self.reason is None and now > self.end and not self.still:
            self.reason = OutOfTime(LATE)
        if self.reason is not None:
            self.wake()
            docker("kill", "--signal=TERM", self.name)
            self.hard = now + self.grace

    @property
    def speed(self):
        """Returns: which part of the cores that its limits of time are made for the box has, from 0 to 1."""
        return min(1, self.cores / self.kind.limits["processors"])

    def slowed(self, now):
        """
        Args:
            now: the time of this look.

        Returns:
            How many seconds the box lost since the last count because it shares the cores; they do not count as work.
        """
        if self.still or self.counted is None:
            return 0
        return (now - self.counted) * (1 - self.speed)

    def count(self, now):
        """
        Args:
            now: the time of this look; until then the box had the same cores.
        """
        self.give_back(self.slowed(now))
        if self.counted is not None:
            self.counted = now

    def give_back(self, lost):
        """
        Args:
            lost: seconds in which the box could not work; it ends so much later.
        """
        self.end, self.stood = self.end + lost, self.stood + lost

    def force(self, now):
        """
        Args:
            now: the time of this look.
        """
        docker("rm", "--force", self.name)
        if now > self.hard + self.grace:
            raise ComputerFault("docker does not end the box")

    def rest(self, now, hold):
        """
        Args:
            now: the time of this look.
            hold: whether the box has to stand still at this moment.

        Returns:
            How many seconds it stood still until now; they do not count as work.
        """
        if hold:
            if not self.still and not docker("pause", self.name).returncode:
                self.still = now
            return 0
        lost = now - self.still if self.still else 0
        self.wake()
        return lost

    def rested(self, now):
        """
        Args:
            now: the time of this look.

        Returns:
            How many seconds the box lost in all, because it stood still or shares the cores, until this moment.
        """
        rest = now - self.still if self.still else self.slowed(now)
        return self.stood + rest

    def wake(self):
        if self.still:
            docker("unpause", self.name)
        self.still = 0

    def use(self, cores):
        """
        Args:
            cores: that the box may use from now on, also while it works.
        """
        if cores == self.cores:
            return
        self.count(time.monotonic())
        self.cores = cores
        if self.client:
            docker("update", f"--cpus={cores}", self.name)

    def give_up(self, fault):
        """
        Args:
            fault: of this computer, because of which nothing more is heard from the box.
        """
        self.fault = fault
        self.let_go()

    def let_go(self):
        for file in list(self.open):
            self.shut(file)
        if self.client:
            self.client.kill()
            self.client.wait()

    def finish(self, fault):
        """
        Args:
            fault: that is known already, or nothing. How the box ended is said by an exception, and nothing of it is left.
        """
        try:
            if fault or self.fault:
                raise fault or self.fault
            self.client.wait(self.grace)
            self.judge(self.parcel)
        except subprocess.TimeoutExpired as error:
            raise ComputerFault("docker does not end the box") from error
        finally:
            self.let_go()
            try:
                if self.parcel:
                    self.parcel.close()
            finally:
                docker("rm", "--force", self.name)

    def judge(self, parcel):
        """
        Args:
            parcel: took the files of the box.
        """
        if isinstance(self.reason, (Cancelled, OutOfTime)):
            raise self.reason
        if self.reason is not None:
            raise OrderFailed(str(self.reason))
        state = self.state()
        if state["OOMKilled"]:
            raise OrderFailed(
                f"the work needs more than {self.kind.limits['memory_gigabytes']} GB of memory"
            )
        if state["ExitCode"] in KILLED:
            raise Killed("something else on this computer ended the box")
        if state["ExitCode"]:
            said = self.log.last_line()
            raise OrderFailed(
                said if said else f"the work ended with the code {state['ExitCode']}"
            )
        if not parcel.whole():
            raise OrderFailed("the box ended without a whole result")

    def state(self):
        """Returns: how the box ended, as docker saw it."""
        way = ("--type=container", "--format={{json .State}}")
        seen = docker("inspect", *way, self.name)
        if seen.returncode:
            raise Interrupted(f"the box is gone: {seen.stderr.strip()[-300:]}")
        state = json.loads(seen.stdout)
        if state["Error"] or state["Status"] == "created":
            raise ComputerFault(
                f"the box did not start: {state['Error'] or state['Status']}"
            )
        if state["Status"] != "exited":
            raise Interrupted("docker lost sight of the box while it worked")
        return state

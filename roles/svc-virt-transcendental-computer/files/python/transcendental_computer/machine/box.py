import json
import os
import selectors
import subprocess
import time
from dataclasses import dataclass

from transcendental_computer.orders.order import Cancelled

NAME = "transcendental-computer-box"
USER = "65534:65534"
LOCKED = (
    "--init",
    f"--name={NAME}",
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
BLOCK, MOST_HEAD = 1 << 20, 200
OUT, SAID, PROGRESS = "out", "said", "progress"
KILLED = (137, 143)


class OrderFailed(Exception):
    pass


class OutOfTime(OrderFailed):
    pass


class ComputerFault(Exception):
    pass


class Interrupted(ComputerFault):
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


def remove():
    docker("rm", "--force", NAME)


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
        if self.size > self.most_bytes:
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
            computer: says when the box has to stand still, and how long it has for a friendly end.
        """
        self.kind, self.card, self.log, self.computer = kind, card, log, computer
        self.grace = computer.settings.grace_seconds
        self.reason, self.end, self.hard = None, 0, None
        self.still, self.stood = 0, 0

    def words(self, task):
        """
        Args:
            task: folders on this computer and where the box finds them, only to read, and what it is told.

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
            f"--memory={memory}",
            f"--memory-swap={memory}",
            f"--cpus={min(limits['processors'], len(os.sched_getaffinity(0)))}",
            f"--pids-limit={limits['processes']}",
            f"--tmpfs=/tmp:rw,nosuid,nodev,size={scratch},mode=1777",
            f"--shm-size={scratch}",
            f"--env=CARD={'yes' if self.card else 'no'}",
            *(["--gpus=all"] if self.card else []),
            *(
                f"--mount=type=bind,source={here},target={there},readonly"
                for here, there in task.mounts.items()
            ),
            self.kind.image,
            *map(str, task.words),
        ]

    def run(self, task, parcel, pulse):
        """
        Args:
            task: what the box sees, what it is told and how many seconds it may run.
            parcel: takes its files.
            pulse: called again and again, says whether the order was cancelled.
        """
        self.still, self.stood = 0, 0
        remove()
        try:
            made = docker("create", *self.words(task))
            if made.returncode:
                away = docker("version").returncode
                fault = Interrupted if away else ComputerFault
                raise fault(f"the box was not made: {made.stderr.strip()[-300:]}")
            self.watch(parcel, task.seconds, pulse)
            self.judge(parcel)
        finally:
            parcel.close()
            remove()

    def watch(self, parcel, seconds, pulse):
        """
        Args:
            parcel: takes the files of the box.
            seconds: it may run.
            pulse: says whether the order was cancelled.
        """
        self.reason, self.end, self.hard = None, time.monotonic() + seconds, None
        with (
            subprocess.Popen(
                ["docker", "start", "--attach", NAME],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            ) as client,
            selectors.DefaultSelector() as ready,
        ):
            ready.register(client.stdout, selectors.EVENT_READ, OUT)
            ready.register(client.stderr, selectors.EVENT_READ, SAID)
            try:
                while ready.get_map():
                    self.step(ready, client, parcel, pulse)
            except BaseException:
                remove()
                raise

    def step(self, ready, client, parcel, pulse):
        self.listen(ready, parcel)
        now = time.monotonic()
        if self.hard is None:
            self.look(now, pulse)
        elif now > self.hard:
            self.force(now, client)

    def listen(self, ready, parcel):
        for key, _ in ready.select(timeout=0.5):
            data = os.read(key.fd, BLOCK)
            if not data:
                ready.unregister(key.fileobj)
            elif key.data == SAID:
                self.log.add(data)
            elif self.reason is None:
                try:
                    parcel.feed(data)
                except BadOutput as error:
                    self.reason = error

    def look(self, now, pulse):
        """
        Args:
            now: the time of this look.
            pulse: says whether the order was cancelled.
        """
        lost = self.cool(now)
        self.end, self.stood = self.end + lost, self.stood + lost
        if self.reason is None and pulse():
            self.reason = Cancelled()
        if self.reason is None and now > self.end and not self.still:
            self.reason = OutOfTime("the work was not done in the time it has")
        if self.reason is not None:
            self.wake()
            docker("kill", "--signal=TERM", NAME)
            self.hard = now + self.grace

    def force(self, now, client):
        """
        Args:
            now: the time of this look.
            client: the docker program that shows the output of the box.
        """
        remove()
        if now > self.hard + self.grace:
            client.kill()
            raise ComputerFault("docker does not end the box")

    def cool(self, now):
        """
        Args:
            now: the time of this look.

        Returns:
            How many seconds the box stood still until now, because the computer was too hot; they do not count as work.
        """
        if self.computer.too_hot():
            if not self.still and not docker("pause", NAME).returncode:
                self.still = now
            return 0
        lost = now - self.still if self.still else 0
        self.wake()
        return lost

    def wake(self):
        if self.still:
            docker("unpause", NAME)
        self.still = 0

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
            raise Interrupted("something else on this computer ended the box")
        if state["ExitCode"]:
            said = self.log.last_line()
            raise OrderFailed(
                said if said else f"the work ended with the code {state['ExitCode']}"
            )
        if not parcel.whole():
            raise OrderFailed("the box ended without a whole result")

    @staticmethod
    def state():
        """Returns: how the box ended, as docker saw it."""
        seen = docker("inspect", "--type=container", "--format={{json .State}}", NAME)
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

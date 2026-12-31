import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, replace
from pathlib import Path

from transcendental_computer.orders.order import NAME as ORDER_NAME
from transcendental_computer.orders.order import READY
from transcendental_computer.orders.safe import Folder
from transcendental_computer.settings_text import held

NAME = re.compile(r"[a-z][a-z0-9-]{0,24}")
KEY = re.compile(
    r"(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(?:256|384|521)|sk-(?:ssh-ed25519|ecdsa-sha2-nistp256)@openssh\.com)"
    r" ([A-Za-z0-9+/]{40,}={0,3})(?: .*)?"
)
ACCOUNT = "tc-"
TRIES, PAUSE, DEEP = 100, 0.1, 100
ORDERS, RESULTS, KINDS = "orders", "results", "kinds.json"
COMMAND = "/usr/local/bin/transcendental-computer"


class SenderError(Exception):
    pass


@dataclass(frozen=True)
class Sender:
    name: str
    folder: Path
    account: str
    kinds: tuple = ()


class Senders:
    def __init__(self, home, settings):
        """
        Args:
            home: the folder of the settings; it also lists the senders and holds their keys.
            settings: of this computer.
        """
        self.home, self.settings = home, settings
        self.list, self.keys = home / "senders", home / "keys"

    def all(self):
        """Returns: all senders of this moment. One may be removed while they are read."""
        found = []
        for path in sorted(self.list.glob("*.json")):
            try:
                paper = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                continue
            folder, kinds = Path(paper["folder"]), tuple(paper.get("kinds", ()))
            found.append(Sender(path.stem, folder, paper["account"], kinds))
        return found

    def one(self, name):
        return next((each for each in self.all() if each.name == name), None)

    def known(self, name):
        """
        Args:
            name: of a sender.

        Returns:
            Everything written down about the sender, the key included.
        """
        key = self.keys / name / ".ssh/authorized_keys"
        return self.one(name), key.read_text(encoding="utf-8") if key.is_file() else ""

    def places(self, name):
        return self.keys / name / "places"

    def add(self, name, key, folder):
        """
        Args:
            name: of the sender.
            key: the public SSH key, or nothing.
            folder: that a cloud program keeps in step, or nothing.

        Returns:
            The sender.
        """
        if not NAME.fullmatch(name):
            raise SenderError(
                "a name has up to 25 small letters, digits and -, and begins with a letter"
            )
        if bool(key) == bool(folder):
            raise SenderError("name either an SSH key or a folder")
        self.home.mkdir(parents=True, exist_ok=True)
        with held(self.home):
            return self.write(name, key, folder)

    def write(self, name, key, folder):
        """
        Args:
            name: of the sender; only one program at a time reads and writes what is known of the senders, else a permission that was just taken away would come back.
            key: the public SSH key, or nothing.
            folder: that a cloud program keeps in step, or nothing.

        Returns:
            The sender.
        """
        there = self.one(name)
        sender = (
            self.by_folder(name, folder)
            if folder
            else Sender(name, self.settings.senders / name, ACCOUNT + name)
        )
        if there:
            sender = replace(sender, kinds=there.kinds)
        if there and there != sender:
            raise SenderError(
                f"{name} is there already and brings orders another way; remove {name} first"
            )
        if key:
            self.by_key(sender, key)
        with Folder.at(sender.folder) as home:
            for each in (ORDERS, RESULTS):
                home.make(each).close()
        if key:
            self.lock(sender)
        self.list.mkdir(parents=True, exist_ok=True)
        self.list.chmod(0o755)
        self.keep(sender)
        return sender

    def keep(self, sender):
        paper = {"folder": str(sender.folder), "account": sender.account}
        paper |= {"kinds": list(sender.kinds)} if sender.kinds else {}
        draft = self.list / f"{sender.name}.draft"
        draft.write_text(json.dumps(paper, indent=2) + "\n", encoding="utf-8")
        draft.chmod(0o644)
        draft.replace(self.list / f"{sender.name}.json")

    def permit(self, name, kind, allowed):
        """
        Args:
            name: of a sender.
            kind: that asks the owner.
            allowed: whether the sender may order it from now on.
        """
        with held(self.home):
            sender = self.one(name)
            if not sender:
                raise SenderError(f"there is no sender {name}")
            others = set(sender.kinds) - {kind}
            kinds = tuple(sorted(others | ({kind} if allowed else set())))
            self.keep(replace(sender, kinds=kinds))

    def by_folder(self, name, folder):
        path = Path(folder)
        if not path.is_absolute() or path.resolve() != path or not path.is_dir():
            raise SenderError(
                f"{folder} must be the whole path of a folder that is there, without links"
            )
        used = next(
            (
                each.name
                for each in self.all()
                if each.folder == path and each.name != name
            ),
            None,
        )
        if used:
            raise SenderError(f"{folder} belongs to {used}")
        return Sender(name, path, "")

    def by_key(self, sender, key):
        """
        Args:
            sender: gets an own account that can do nothing but bring orders.
            key: the public SSH key.
        """
        found = KEY.fullmatch(key.strip())
        if not found:
            raise SenderError(
                "this is no public SSH key; it begins with ssh-ed25519, ecdsa-sha2 or ssh-rsa"
            )
        home = self.keys / sender.name
        ssh = home / ".ssh"
        ssh.mkdir(mode=0o755, parents=True, exist_ok=True)
        line = (
            f'restrict,command="{COMMAND} door {sender.name}" {found[1]} {found[2]}\n'
        )
        (ssh / "authorized_keys").write_text(line, encoding="utf-8")
        for path, mode in (
            (self.keys, 0o755),
            (home, 0o755),
            (ssh, 0o755),
            (ssh / "authorized_keys", 0o644),
        ):
            path.chmod(mode)
        if system("getent", "passwd", sender.account, check=False).returncode:
            system(
                "useradd",
                "--system",
                "--user-group",
                "--no-create-home",
                "--home-dir",
                str(home),
                "--shell",
                "/bin/sh",
                sender.account,
                check=True,
            )
            system("usermod", "--password", "*", sender.account, check=True)
        sender.folder.mkdir(parents=True, exist_ok=True)

    def lock(self, sender):
        """
        Args:
            sender: with an account; the folder opens for this account alone, and only orders can be written.
        """
        self.settings.folder.chmod(0o711)
        self.settings.senders.chmod(0o711)
        places = self.places(sender.name)
        places.mkdir(mode=0o700, exist_ok=True)
        user, group = (
            int(system("id", flag, sender.account, check=True).stdout)
            for flag in ("-u", "-g")
        )
        for path, owner, mode in (
            (sender.folder, 0, 0o750),
            (sender.folder / RESULTS, 0, 0o750),
            (sender.folder / ORDERS, user, 0o750),
            (places, user, 0o700),
        ):
            os.chown(path, owner, group)
            path.chmod(mode)

    def remove(self, name):
        """
        Args:
            name: of the sender; orders and results stay, closed for everybody but root.

        Returns:
            The sender as it was.
        """
        with held(self.home):
            sender = self.one(name)
            if not sender:
                raise SenderError(f"there is no sender {name}")
            if sender.account:
                shutil.rmtree(self.keys / name, ignore_errors=True)
                self.close(sender.account)
                os.chown(sender.folder, 0, 0)
                sender.folder.chmod(0o700)
            (self.list / f"{name}.json").unlink()
        return sender

    @staticmethod
    def close(account):
        """
        Args:
            account: that goes, with everything it still runs.
        """
        system("pkill", "--signal", "KILL", "--uid", account, check=False)
        for _ in range(TRIES):
            if system("pgrep", "--uid", account, check=False).returncode:
                break
            time.sleep(PAUSE)
        if not system("getent", "passwd", account, check=False).returncode:
            system("userdel", account, check=True)


def system(*words, check):
    """
    Args:
        words: a program of the system and what it is told.
        check: whether a fault of it ends this one.

    Returns:
        What came back.
    """
    answer = subprocess.run(
        words, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False
    )
    if check and answer.returncode:
        raise SenderError(f"{words[0]} failed: {answer.stderr.strip()}")
    return answer


def use(folder, most):
    """
    Args:
        folder: with the orders of one sender.
        most: how many files and folders are counted at most.

    Returns:
        How many bytes and how many files lie in it. What cannot be counted is more than all that may be there.
    """
    try:
        with Folder.at(folder) as place:
            return place.use(most, DEEP)
    except OSError:
        return (0, most + 1) if folder.exists() else (0, 0)


def unfinished(folder):
    """
    Args:
        folder: with the orders of one sender.

    Returns:
        The names of the orders without READY. They are never deleted, so sender and owner have to know them.
    """
    try:
        names = sorted(name for name in os.listdir(folder) if is_order(name))
        return [name for name in names if not (folder / name / READY).exists()]
    except OSError:
        return []


def is_order(name):
    return bool(ORDER_NAME.fullmatch(name))

import errno
import os
import secrets
import stat
import time
from pathlib import Path

BLOCK = 1 << 20
FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
PASS = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
WRITE = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
DRAFT = ".draft"
PATIENCE = 10


class NotPlain(OSError):
    pass


def plain(state):
    """
    Args:
        state: what the system says about a file.

    Returns:
        Whether it is a file of its own: no link, no device, no second name of another file.
    """
    return stat.S_ISREG(state.st_mode) and state.st_nlink == 1


class Folder:
    def __init__(self, number):
        """
        Args:
            number: of an open folder. Everything below is reached from it, so no link can lead away.
        """
        self.number = number

    @classmethod
    def at(cls, path):
        """
        Args:
            path: the whole path of a folder; no part of it may be a link.

        Returns:
            It, open.
        """
        root, *parts = Path(path).parts
        place = cls(os.open(root, PASS))
        for number, part in enumerate(parts, start=1):
            with place:
                way = FOLDER if number == len(parts) else PASS
                place = cls(os.open(part, way, dir_fd=place.number))
        return place

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        os.close(self.number)

    def below(self, name):
        return Folder(os.open(name, FOLDER, dir_fd=self.number))

    def make(self, name):
        """
        Args:
            name: of a folder below this one, which may be there already.

        Returns:
            It, open. It belongs to whoever owns this one.
        """
        try:
            os.mkdir(name, 0o750, dir_fd=self.number)
        except FileExistsError:
            return self.below(name)
        made = self.below(name)
        made.hand_over(made.number, self.number)
        made.sync()
        self.sync()
        return made

    def sync(self):
        """Returns: nothing; after this the names in it outlive a power cut, where the disk can promise that."""
        try:
            os.fsync(self.number)
        except OSError as error:
            if error.errno not in (errno.EINVAL, errno.ENOTSUP):
                raise

    @staticmethod
    def hand_over(number, home):
        owner = os.fstat(home)
        if os.geteuid() == 0:
            os.fchown(number, owner.st_uid, owner.st_gid)

    def names(self):
        with os.scandir(self.number) as entries:
            return sorted(entry.name for entry in entries)

    def state(self, name):
        """
        Args:
            name: of something below this folder.

        Returns:
            What the system says about it, or nothing when it is not there.
        """
        try:
            return os.stat(name, dir_fd=self.number, follow_symlinks=False)
        except FileNotFoundError:
            return None

    def has(self, name):
        return self.state(name) is not None

    def is_folder(self, name):
        state = self.state(name)
        return state is not None and stat.S_ISDIR(state.st_mode)

    def reader(self, name):
        """
        Args:
            name: of a plain file below this folder.

        Returns:
            It, open for reading.
        """
        number = os.open(name, READ, dir_fd=self.number)
        if not plain(os.fstat(number)):
            os.close(number)
            raise NotPlain(errno.EINVAL, f"{name!a} is not a plain file")
        return os.fdopen(number, "rb")

    def read(self, name, most):
        """
        Args:
            name: of a plain file below this folder.
            most: how many bytes it may have.

        Returns:
            What is in it.
        """
        with self.reader(name) as file:
            data = file.read(most + 1)
        if len(data) > most:
            raise NotPlain(errno.EFBIG, f"{name!a} is too large")
        return data

    def write(self, name, blocks):
        """
        Args:
            name: of the file, which appears only when it is whole. After this it outlives a power cut.
            blocks: its content, piece by piece.
        """
        self.remove(DRAFT)
        number = os.open(DRAFT, WRITE, 0o640, dir_fd=self.number)
        with os.fdopen(number, "wb") as file:
            self.hand_over(number, self.number)
            for block in blocks:
                file.write(block)
            file.flush()
            os.fsync(number)
        os.replace(DRAFT, name, src_dir_fd=self.number, dst_dir_fd=self.number)
        self.sync()

    def remove(self, name):
        """
        Args:
            name: of a file, a link or a whole folder below this one; it may be missing.
        """
        if self.is_folder(name):
            with self.below(name) as folder:
                folder.clear(time.monotonic() + PATIENCE)
            os.rmdir(name, dir_fd=self.number)
            return
        try:
            os.unlink(name, dir_fd=self.number)
        except FileNotFoundError:
            return

    def clear(self, end):
        """
        Args:
            end: when to give up. What lies deeper is moved up first, so no depth is too much.
        """
        while names := self.names():
            if time.monotonic() > end:
                raise NotPlain(errno.ETIMEDOUT, "a folder does not get empty")
            for name in names:
                if self.is_folder(name):
                    self.lift(name)
                    os.rmdir(name, dir_fd=self.number)
                else:
                    os.unlink(name, dir_fd=self.number)

    def lift(self, name):
        """
        Args:
            name: of a folder below this one; its files are deleted, its folders come up into this one.
        """
        with self.below(name) as inner:
            for each in inner.names():
                if inner.is_folder(each):
                    way = {"src_dir_fd": inner.number, "dst_dir_fd": self.number}
                    os.rename(each, secrets.token_hex(16), **way)
                else:
                    os.unlink(each, dir_fd=inner.number)

    def use(self, most, deep):
        """
        Args:
            most: how many files and folders are counted at most.
            deep: how many folders may lie in one another.

        Returns:
            How many bytes and how many files and folders lie in it.
        """
        size, count = 0, 0
        for name in self.names():
            state = self.state(name)
            if state is None:
                continue
            count += 1
            if stat.S_ISDIR(state.st_mode):
                if not deep:
                    raise NotPlain(errno.ELOOP, "too many folders in one another")
                try:
                    inner = self.below(name)
                except FileNotFoundError:
                    continue
                with inner:
                    more = inner.use(most - count, deep - 1)
                size, count = size + more[0], count + more[1]
            else:
                size += state.st_size
            if count > most:
                break
        return size, count


def sync(path):
    """
    Args:
        path: file or folder of this program; after this what it holds outlives a power cut.
    """
    number = os.open(path, READ)
    try:
        os.fsync(number)
    finally:
        os.close(number)


def put_down(path, text):
    """
    Args:
        path: of a file of this program. It holds either the old or the new text as a whole, also after a power cut.
        text: the new one.
    """
    draft = path.with_name(f"{path.name}.draft")
    with draft.open("w", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    draft.replace(path)
    sync(path.parent)


def settle(folder):
    """
    Args:
        folder: of this program; after this all in it is on the disk and outlives a power cut.
    """
    for path in [*folder.rglob("*"), folder]:
        sync(path)


def blocks(file):
    """
    Args:
        file: open for reading.

    Returns:
        Its content, piece by piece.
    """
    return iter(lambda: file.read(BLOCK), b"")

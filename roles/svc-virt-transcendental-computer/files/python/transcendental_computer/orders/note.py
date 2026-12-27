import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

WAITING, RUNNING, DONE, FAILED, CANCELLED = (
    "waiting",
    "running",
    "done",
    "failed",
    "cancelled",
)
OVER = (DONE, FAILED, CANCELLED)
FILE = "note.json"


@dataclass
class Note:
    sender: str
    order: str
    seen: float
    size: int
    made: int
    state: str
    started: float
    used_seconds: float
    aside_until: float
    card: bool
    mark: str
    gap: str
    gap_mark: str
    gap_since: float
    reason: str
    sentence: str
    finished: float
    delete_on: str

    @classmethod
    def new(cls, sender, order, seen, size):
        return cls(
            sender,
            order,
            seen,
            size,
            0,
            WAITING,
            0,
            0,
            0,
            True,
            "",
            "",
            "",
            0,
            "",
            "",
            0,
            "",
        )

    @property
    def over(self):
        return self.state in OVER


class Book:
    def __init__(self, work, resume):
        """
        Args:
            work: folder of the program; for each order it holds a folder with its note, its copy and its pieces.
            resume: whether an order that was running waits again, because the program just started.
        """
        self.work = Path(work)
        self.notes = {}
        for path in sorted(self.work.glob(f"*/*/{FILE}")):
            note = Note(**json.loads(path.read_text(encoding="utf-8")))
            note.state = WAITING if resume and note.state == RUNNING else note.state
            self.notes[note.sender, note.order] = note

    def home(self, note):
        return self.work / note.sender / note.order

    def keep(self, note):
        """
        Args:
            note: to be written down, so that it is still known after a power cut.
        """
        home = self.home(note)
        home.mkdir(parents=True, exist_ok=True)
        draft = home / f"{FILE}.draft"
        with draft.open("w", encoding="utf-8") as file:
            file.write(json.dumps(asdict(note), indent=2) + "\n")
            file.flush()
            os.fsync(file.fileno())
        draft.replace(home / FILE)
        self.notes[note.sender, note.order] = note

    def of(self, sender):
        return [note for (name, _), note in self.notes.items() if name == sender]

    def senders(self):
        return {sender for sender, _ in self.notes}

    def forget(self, note):
        self.notes.pop((note.sender, note.order), None)

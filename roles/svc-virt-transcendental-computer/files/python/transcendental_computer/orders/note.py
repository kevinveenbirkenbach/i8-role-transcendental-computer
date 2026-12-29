import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from transcendental_computer.orders.safe import sync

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
    card_fault: str = ""
    falls: int = 0
    card_falls: int = 0
    lost_seconds: float = 0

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

    def count_fall(self, card, number):
        """
        Args:
            card: whether the run has the graphics card.
            number: 1 before the run, because nobody knows yet whether the computer survives it, and -1 after it.
        """
        if card:
            self.card_falls += number
        else:
            self.falls += number

    @property
    def lost(self):
        """
        Returns:
            How much of its time went to runs that were interrupted, as the end of a sentence, or nothing.
        """
        minutes = round(self.lost_seconds / 60)
        if not minutes:
            return ""
        return f"; interruptions took {minutes} minute{'s' if minutes > 1 else ''} of its time"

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
        sync(home)
        self.notes[note.sender, note.order] = note

    def of(self, sender):
        return [note for (name, _), note in self.notes.items() if name == sender]

    def senders(self):
        return {sender for sender, _ in self.notes}

    def forget(self, note):
        self.notes.pop((note.sender, note.order), None)

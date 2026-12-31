import contextlib
import json
import shutil
from dataclasses import asdict, dataclass
from pathlib import Path

from transcendental_computer.orders import wish
from transcendental_computer.orders.safe import put_down

WAITING, RUNNING, DONE, FAILED, CANCELLED = (
    "waiting",
    "running",
    "done",
    "failed",
    "cancelled",
)
OVER = (DONE, FAILED, CANCELLED)
CARD, PROCESSOR = "card", "processor"
FILE, MOST_FALLS = "note.json", 3
DRAFTS = ("draft", "drafts")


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
    served: float = 0
    flying: str = ""
    suspect: bool = False
    shared_falls: int = 0
    kind: str = ""
    killed: int = 0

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

    def take_off(self, card):
        """
        Args:
            card: whether the boxes of this order have the graphics card. From now on the note holds one fall more, however many boxes work, because nobody knows yet whether the computer survives them.
        """
        if not self.flying:
            self.flying = CARD if card else PROCESSOR
            self.count(1)

    def land(self):
        """Returns: nothing; the computer survived, so the fall is taken back."""
        if self.flying:
            self.count(-1)
        self.flying = ""

    def count(self, number):
        if self.flying == CARD:
            self.card_falls += number
        else:
            self.falls += number

    def crashed(self, beside):
        """
        Args:
            beside: whether boxes of another order worked too when the computer went down. Then nobody knows which order it was, so none of them is charged, and each has to show alone that it does no harm.
        """
        if beside:
            self.land()
            self.suspect, self.shared_falls = True, self.shared_falls + 1
        self.flying = ""

    def proved(self):
        """Returns: nothing; a box of this order did its work, so earlier falls do not count any more."""
        self.falls = self.card_falls = self.killed = 0
        self.suspect = self.shared_falls >= MOST_FALLS

    @property
    def careful(self):
        """Returns: whether this order gets one box at a time, and no other order beside it."""
        return self.suspect or self.falls + self.card_falls > bool(self.flying)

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
            resume: whether an order that was running waits again, because the program just started. What a box or a copy left half done goes then.
        """
        self.work = Path(work)
        self.notes = {}
        for path in sorted(self.work.glob(f"*/*/{FILE}")):
            note = Note(**json.loads(path.read_text(encoding="utf-8")))
            note.state = WAITING if resume and note.state == RUNNING else note.state
            self.notes[note.sender, note.order] = note
        if resume:
            flying = [note for note in self.notes.values() if note.flying]
            for note in flying:
                note.crashed(beside=len(flying) > 1)
                self.keep(note)
            for name in DRAFTS:
                for path in self.work.glob(f"*/*/{name}"):
                    shutil.rmtree(path, ignore_errors=True)
        self.wishes = {}
        with contextlib.suppress(OSError, ValueError):
            self.refresh()

    def refresh(self):
        """
        Returns:
            Nothing; after this the wishes of the owner are those of this moment. For one that cannot be read the last one counts, and it is named when all others are read.
        """
        wishes, wrong = {}, []
        for key, note in self.notes.items():
            if note.over:
                continue
            try:
                wishes[key] = wish.read(self.home(note))
            except (OSError, ValueError, TypeError) as error:
                wishes[key] = self.wish(note)
                wrong.append(f"{note.sender}/{note.order}: {error}")
        self.wishes = wishes
        if wrong:
            raise ValueError(", ".join(wrong))

    def wish(self, note):
        return self.wishes.get((note.sender, note.order), wish.Wish())

    def home(self, note):
        return self.work / note.sender / note.order

    def keep(self, note):
        """
        Args:
            note: to be written down, so that it is still known after a power cut.
        """
        home = self.home(note)
        home.mkdir(parents=True, exist_ok=True)
        put_down(home / FILE, json.dumps(asdict(note), indent=2) + "\n")
        self.notes[note.sender, note.order] = note

    def of(self, sender):
        return [note for (name, _), note in self.notes.items() if name == sender]

    def senders(self):
        return {sender for sender, _ in self.notes}

    def forget(self, note):
        self.notes.pop((note.sender, note.order), None)

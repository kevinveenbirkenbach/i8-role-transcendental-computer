import json
from datetime import UTC, datetime, timedelta

from transcendental_computer.steering.limits import Refused

FILE, STALE = (
    "state.json",
    "the program has not looked at its orders yet, it does not run",
)
DAMAGED = "the state is damaged, the program writes a new one at its next look"


def as_time(moment):
    return moment.isoformat(timespec="milliseconds")


class View:
    def __init__(self, computer, works):
        """
        Args:
            computer: says how much of it is in use.
            works: all orders that are worked on now, with their boxes.
        """
        self.computer, self.works = computer, works

    def write(self, waiting, blocked):
        """
        Args:
            waiting: for each order that waits its note, its place and why it waits.
            blocked: why no further box begins, or nothing.
        """
        settings, now = self.computer.settings, datetime.now(UTC)
        paper = {
            "written_at": as_time(now),
            "mode": settings.mode,
            "pause": settings.pause,
            "stands_still_because": self.computer.stands_still() or None,
            "no_box_begins_because": blocked or None,
            "computer": self.computer.use(card=bool(self.works.awake)),
            "running": [self.running(work, now) for work in self.works.all.values()],
            "waiting": [self.waiting(*each) for each in waiting],
        }
        path = settings.work / FILE
        draft = path.with_name(f"{FILE}.draft")
        draft.write_text(json.dumps(paper, indent=2) + "\n", encoding="utf-8")
        draft.replace(path)

    def running(self, work, now):
        """
        Args:
            work: an order that has its turn.
            now: the time of this look.

        Returns:
            What the hub shows about it.
        """
        still, left = work.paused or self.computer.settings.pause, work.left()
        cores = sum(run.box.cores for run in work.awake)
        return {
            "sender": work.note.sender,
            "order": work.note.order,
            "kind": work.note.kind or None,
            "state": "paused" if still else "running",
            "percent": int(100 * work.share()),
            "expected_end": None
            if still or left is None
            else as_time(now + timedelta(seconds=left)),
            "boxes": len(work.runs),
            "cores": 0 if still else round(cores, 2),
            "graphics_card": work.card,
            "sentence": work.sentence,
        }

    @staticmethod
    def waiting(note, place, sentence, paused):
        """
        Args:
            note: of an order that waits.
            place: in the line.
            sentence: why it waits.
            paused: whether the owner lets it wait.

        Returns:
            What the hub shows about it.
        """
        return {
            "sender": note.sender,
            "order": note.order,
            "kind": note.kind or None,
            "state": "paused" if paused else "waiting",
            "place": place,
            "expected_end": None,
            "sentence": sentence,
        }


def read(settings):
    """
    Args:
        settings: of this computer.

    Returns:
        What the program saw at its last look, and how many seconds ago that was. Nothing is written.
    """
    try:
        paper = json.loads((settings.work / FILE).read_text(encoding="utf-8"))
        age = datetime.now(UTC) - datetime.fromisoformat(paper["written_at"])
    except FileNotFoundError as error:
        raise Refused(STALE) from error
    except (ValueError, TypeError, KeyError) as error:
        raise Refused(DAMAGED) from error
    return {"seconds_old": round(max(0, age.total_seconds()), 1)} | paper

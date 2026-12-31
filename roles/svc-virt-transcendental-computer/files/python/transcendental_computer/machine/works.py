import contextlib
import selectors

from transcendental_computer.machine.box import ComputerFault, Interrupted, docker
from transcendental_computer.machine.computer import Kept

STOPPED = "the program was stopped"
SLEEPS = "a box that was paused goes on first"


def share(cores, order_cores, wanted):
    """
    Args:
        cores: that all boxes may use together.
        order_cores: that the boxes of one order may use together.
        wanted: for each order how many cores each of its boxes can use at most.

    Returns:
        For each order what each of its boxes gets: all the same, and what one cannot use goes to the others.
    """
    most = sorted(
        (min(want, order_cores / len(wants)), order, number)
        for order, wants in wanted.items()
        for number, want in enumerate(wants)
    )
    given, left = {order: [0] * len(wants) for order, wants in wanted.items()}, cores
    for done, (want, order, number) in enumerate(most):
        part = min(want, left / (len(most) - done))
        given[order][number] = int(100 * part) / 100
        left -= part
    return given


def guarded(box, step, *words):
    """
    Args:
        box: that is looked after; a fault of this computer ends this one and never reaches the others.
        step: what is done with it.
        words: for the step.
    """
    try:
        step(*words)
    except (ComputerFault, OSError) as error:
        box.give_up(error)


class Works:
    def __init__(self, computer):
        """
        Args:
            computer: says how many cores the boxes get and whether it is too hot.
        """
        self.computer, self.all = computer, {}
        self.ready, self.why = selectors.DefaultSelector(), SLEEPS

    def of(self, note):
        return self.all.get((note.sender, note.order))

    def open(self, work):
        self.all[work.note.sender, work.note.order] = work

    def close(self, work):
        self.all.pop((work.note.sender, work.note.order), None)

    @property
    def runs(self):
        return [run for work in self.all.values() for run in work.runs]

    @property
    def awake(self):
        """Returns: the boxes of all orders that work at this moment."""
        return [run for work in self.all.values() for run in work.awake]

    @property
    def asleep(self):
        """Returns: the boxes of all orders that go on when there is room for them."""
        return [run for work in self.all.values() for run in work.asleep]

    def kept(self, note, own):
        """
        Args:
            note: of the order that wants a box.
            own: how many bytes of memory this box may take.

        Returns:
            What the boxes that work may still take. As long as they all belong to this order nothing is kept, because it could only harm itself.
        """
        others = [
            work for work in self.all.values() if work.awake and work.note is not note
        ]
        memory = sum(run.box.wants() for run in self.awake if others)
        return Kept(own, memory, sum(work.unwritten() for work in others))

    def wake(self):
        """
        Returns:
            Nothing; boxes of an order that goes on after a pause begin again one by one, by the same rules as new ones.
        """
        for work in self.all.values():
            for run in work.runs:
                run.asleep = run.asleep or work.paused
            for run in work.asleep:
                if not self.fits(work, run):
                    break
                run.asleep = False
                self.computer.begun()

    def fits(self, work, run):
        """
        Args:
            work: an order.
            run: one of its boxes, which sleeps.

        Returns:
            Whether this box can go on beside those that work.
        """
        awake = [each for each in self.all.values() if each.awake]
        self.why = SLEEPS
        if not awake:
            return True
        if work.note.careful or any(each.note.careful for each in awake):
            return False
        kept = self.kept(work.note, run.box.wants())
        reason = self.computer.beside(len(self.awake), kept)
        self.why = reason or SLEEPS
        return not reason

    def listen(self, seconds):
        """
        Args:
            seconds: how long to wait at most until a box says something.
        """
        for key, _ in self.ready.select(seconds):
            box, what = key.data
            if key.fileobj in box.open:
                guarded(box, box.hear, key.fileobj, what)

    def round(self, seconds):
        """
        Args:
            seconds: how long to wait at most until a box says something. After that each one is looked after once.
        """
        self.listen(seconds)
        self.wake()
        self.divide()
        still = bool(self.computer.stands_still())
        for work in self.all.values():
            work.watch_time()
            for run in work.runs:
                if not run.over:
                    guarded(run.box, run.box.tend, still or run.asleep)

    def divide(self):
        """Returns: nothing; each box gets its share of the cores, also a box that works already."""
        boxes = {key: work.boxes for key, work in self.all.items()}
        wanted = {
            key: [box.kind.limits["processors"] for box in each]
            for key, each in boxes.items()
        }
        most = self.computer.settings.order_cores
        for key, parts in share(self.computer.cores(), most, wanted).items():
            for box, cores in zip(boxes[key], parts, strict=True):
                guarded(box, box.use, cores)

    def halt(self):
        """Returns: nothing; all boxes that still work end at once."""
        working = [run for run in self.runs if not run.over]
        for run in working:
            run.fault = Interrupted(STOPPED)
        if working:
            with contextlib.suppress(ComputerFault):
                docker("rm", "--force", *(run.box.name for run in working))

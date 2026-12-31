import time
from functools import partial

from transcendental_computer.machine.box import ComputerFault, OrderFailed, clear
from transcendental_computer.machine.maker import Maker
from transcendental_computer.machine.work import Work
from transcendental_computer.machine.works import Works
from transcendental_computer.orders import note as state
from transcendental_computer.orders.answers import Answer, Answers, say
from transcendental_computer.orders.entrance import CANCELLED, Entrance
from transcendental_computer.orders.kind import Refused
from transcendental_computer.orders.line import line
from transcendental_computer.orders.order import Cancelled, Incomplete
from transcendental_computer.orders.queue import Queue
from transcendental_computer.orders.room import Room
from transcendental_computer.steering.state import View

BY_OWNER = "the owner of the big computer cancelled the order"
HELD = "the owner of the big computer lets this order wait"
SLEEPS = "the pause is over, it goes on as soon as there is room beside the others"
NOT_ALLOWED = "the owner of the big computer does not allow this kind of work any more"
NO_ROOM = "the disk of the big computer was full for too long, and of all waiting orders this one took most of it"
WAIT = 0.5
FAULTS = (OSError, ValueError, ComputerFault)


class Station:
    def __init__(self, computer, senders, kinds, book):
        """
        Args:
            computer: that does the work, with its settings.
            senders: gives all senders of this moment.
            kinds: all kinds of work, by name.
            book: the notes about all orders.
        """
        self.computer = computer
        self.senders, self.book = senders, book
        self.answers, self.works = Answers(computer, book), Works(computer)
        self.view, self.room = View(computer, self.works), Room(computer)
        self.maker = Maker(computer, kinds, book, self.works)
        self.entrance = Entrance(self.maker, self.answers)
        self.queue = Queue(self.maker)
        self.next_look, self.troubles = 0, {}

    @property
    def settings(self):
        """Returns: the settings of this moment; the owner may change them at any time."""
        return self.computer.settings

    @property
    def known(self):
        """Returns: the senders of the last look, by name."""
        return self.queue.known

    @property
    def busy(self):
        """Returns: why no work at all begins at this moment, or nothing."""
        return self.queue.busy

    def pulse(self, work):
        """
        Args:
            work: an order whose files are copied at this moment. The boxes and the senders are looked after meanwhile.

        Returns:
            Whether it was cancelled.
        """
        self.tend(0)
        return work.cancelled

    def tend(self, seconds):
        """
        Args:
            seconds: how long to wait at most until a box says something.
        """
        self.works.round(seconds)
        if time.monotonic() >= self.next_look:
            self.look()

    def look(self):
        self.computer.refresh()
        senders = self.queue.known = {each.name: each for each in self.senders()}
        for name in self.book.senders() - senders.keys():
            for note in self.book.of(name):
                self.entrance.leave(note)
        for sender in senders.values():
            self.guarded(sender, self.entrance.look_at, sender)
        self.keep_to_permissions()
        self.obey()
        waiting = []
        for place, (name, order) in enumerate(line(self.book, self.works.all), start=1):
            note = self.book.notes[name, order]
            more = {"place": place, "sentence": self.why(note, place)}
            self.guarded(senders[name], self.answers.tell, senders[name], note, more)
            waiting.append((note, place, more["sentence"], self.book.wish(note).pause))
        self.show_running(senders)
        self.tried(
            "the state for the hub", self.view.write, waiting, self.queue.blocked
        )
        self.next_look = time.monotonic() + self.settings.look_seconds

    def keep_to_permissions(self):
        """Returns: nothing; work ends that its sender may not order any more."""
        for work in self.works.all.values():
            sender = self.known.get(work.sender.name)
            if work.kind and sender:
                if work.kind.name not in self.maker.kinds_of(sender):
                    work.fail(OrderFailed(NOT_ALLOWED), card=False)

    def obey(self):
        """Returns: nothing; from now on what the owner wants of single orders counts."""
        self.tried("a wish of the owner", self.book.refresh)
        for key, wish in list(self.book.wishes.items()):
            note = self.book.notes[key]
            work = self.works.of(note)
            if work:
                work.paused = wish.pause
            if wish.cancel and work:
                work.cancel()
            elif wish.cancel and note.sender in self.known:
                sender = self.known[note.sender]
                self.answers.reply(sender, note, state.CANCELLED, BY_OWNER)

    def show_running(self, senders):
        """
        Args:
            senders: all of this moment, by name. While a result is handed over its status is left alone.
        """
        still = self.computer.stands_still()
        general = f"the big computer stands still: {still}" if still else ""
        for work in self.works.all.values():
            note = work.note
            held = SLEEPS if work.asleep and not work.awake else general
            work.sentence = HELD if work.paused else held
            told = note.state == state.RUNNING and not work.handing_over
            if told and note.sender in senders:
                more = {"percent": self.percent(work), "sentence": work.sentence}
                sender = senders[note.sender]
                self.guarded(sender, self.answers.tell, sender, note, more)

    @staticmethod
    def percent(work):
        return int(100 * work.share())

    def why(self, note, place):
        """
        Args:
            note: of an order that waits.
            place: in the line.

        Returns:
            Why it waits, as a sentence.
        """
        if self.book.wish(note).pause:
            return HELD
        if note.reason:
            return note.reason
        if self.busy:
            return f"the big computer is busy: {self.busy}{note.lost}"
        before = place - 1 + len(self.works.all)
        turn = f"orders before this one: {before}" if before else "it is the next one"
        return f"{turn}{note.lost}"

    def guarded(self, sender, work, *words):
        """
        Args:
            sender: whose folder is used; a fault in it is said once and never reaches the others.
            work: uses it.
            words: for work.
        """
        self.tried(f"the folder of {sender.name}", work, *words)

    def tried(self, what, work, *words):
        """
        Args:
            what: is used; a fault in it is said once, and the program goes on.
            work: uses it.
            words: for work.
        """
        key = (what, work.__name__)
        try:
            work(*words)
        except (OSError, ValueError, RecursionError) as error:
            if self.troubles.get(key) != str(error):
                say(f"{what} cannot be used: {error}")
            self.troubles[key] = str(error)
        else:
            self.troubles.pop(key, None)

    def turn(self):
        """
        Returns:
            Whether an order got its turn. Boxes that still work go on in the next turn; after a fault that nobody caught none is left, because nobody would look after them.
        """
        try:
            return self.go_on()
        except (SystemExit, *FAULTS):
            self.stop()
            raise

    def go_on(self):
        """
        Returns:
            Whether an order ended or went back into the line; without one it goes on until no box works any more.
        """
        self.look()
        while True:
            if all(work.paused for work in self.works.all.values()):
                if self.end_blocker():
                    return True
            self.fill()
            if self.conclude():
                return True
            if not self.works.all:
                return False
            self.await_boxes()
            if self.conclude():
                return True

    def await_boxes(self):
        """
        Returns:
            Nothing; what ended boxes made is taken over. After that the senders are looked at, so that the free place goes to whoever is next now.
        """
        self.tend(0 if any(run.over for run in self.works.runs) else WAIT)
        if any(run.over for run in self.works.runs):
            for work in self.works.all.values():
                self.maker.collect(work)
            self.look()

    def end_blocker(self):
        """Returns: whether an order ended because it kept the others from the disk."""
        waiting = [self.book.notes[key] for key in line(self.book, self.works.all)]
        waiting = [note for note in waiting if note.sender in self.known]
        ready = [note for note in waiting if self.queue.may_begin(note)]
        for note in self.room.blockers(waiting, ready):
            self.answers.reply(self.known[note.sender], note, state.FAILED, NO_ROOM)
            if note.over:
                return True
        return False

    def fill(self):
        """Returns: nothing; boxes begin as long as an order has work for one and the computer has room."""
        while note := self.queue.next():
            self.start(note)
        for work in list(self.works.all.values()):
            if not (work.runs or work.ending or work.done):
                self.pause(work.note)
                self.works.close(work)

    def start(self, note):
        """
        Args:
            note: of the order that gets one more box. Should this program die now, others get their turn first. While its files were copied the others went on, and the owner may have paused it or taken a permission away, so all of this is looked at once more before its first box.
        """
        work = self.works.of(note)
        try:
            if not work:
                work = Work(self.known[note.sender], note, self.book.home(note))
                self.works.open(work)
                self.open(work)
                self.keep_to_permissions()
                full = self.works.awake and not self.queue.has_room(note)
                if work.paused or full:
                    return
            if not work.ending:
                self.begin(work)
        except (
            Refused,
            OrderFailed,
            Cancelled,
            Incomplete,
            ComputerFault,
            OSError,
        ) as error:
            work.fail(error, card=False)

    def open(self, work):
        """
        Args:
            work: an order that gets its turn.
        """
        note = work.note
        note.aside_until = time.time() + self.settings.fault_seconds
        self.book.keep(note)
        kind, paper = self.maker.fetch(work, partial(self.pulse, work))
        note.state, note.reason, note.started = state.RUNNING, "", time.time()
        note.kind = kind.name
        note.gap, note.gap_since = "", 0
        self.book.keep(note)
        self.maker.prepare(work, kind, paper)
        self.answers.tell(work.sender, note, {"percent": self.percent(work)})

    def begin(self, work):
        """
        Args:
            work: an order that gets one more box.
        """
        if not self.works.runs:
            clear()
        self.maker.begin(work)
        self.computer.begun()

    def conclude(self):
        """Returns: whether an order ended or went back into the line."""
        over = [
            work
            for work in self.works.all.values()
            if not work.runs and (work.ending or work.done)
        ]
        for work in over:
            try:
                self.settle(work)
            finally:
                self.works.close(work)
        return bool(over)

    def settle(self, work):
        """
        Args:
            work: an order without a box that works; it gets its answer, or it waits again.
        """
        sender, note = work.sender, work.note
        try:
            if work.ending:
                raise work.ending
            self.hand_over(work)
        except (Refused, OrderFailed) as error:
            self.answers.reply(sender, note, state.FAILED, str(error))
        except Cancelled:
            self.cancel(sender, note)
        except Incomplete as error:
            self.wait_for_files(sender, note, str(error))
        except (ComputerFault, OSError) as error:
            say(
                f"{note.sender}/{note.order} waits, the fault is on this computer: {error}"
            )
            note.state, note.reason = (
                state.WAITING,
                f"the big computer has a fault and tries again later{note.lost}",
            )
            self.book.keep(note)

    def hand_over(self, work):
        """
        Args:
            work: an order that is done.
        """
        work.handing_over = True
        answer = Answer(state.DONE, "", *self.maker.report(work))
        pulse = partial(self.pulse, work)
        self.answers.give(work.sender, work.note, answer, pulse)

    def stop(self):
        """Returns: nothing; all boxes end now, what is finished stays, and every order waits again."""
        self.works.halt()
        begun = list(self.works.all.values())
        for work in begun:
            self.maker.collect(work)
            self.works.close(work)
        notes = [work.note for work in begun]
        for note in self.book.notes.values():
            if note.state == state.RUNNING or note in notes and not note.over:
                note.land()
                self.pause(note)

    def pause(self, note):
        note.state, note.reason, note.aside_until = state.WAITING, "", 0
        self.book.keep(note)

    def cancel(self, sender, note):
        """
        Args:
            sender: who ordered. Without this sender nobody is left who could get an answer.
            note: of the order.
        """
        if any(each.name == sender.name for each in self.senders()):
            owner = self.book.wish(note).cancel
            sentence = BY_OWNER if owner else CANCELLED
            self.answers.reply(sender, note, state.CANCELLED, sentence)
        else:
            self.answers.forget(note)

    def wait_for_files(self, sender, note, gap):
        """
        Args:
            sender: who ordered.
            note: of the order.
            gap: what is not complete yet; a cloud may still be copying.
        """
        note.gap_since = note.gap_since or time.time()
        if time.time() - note.gap_since > self.settings.incomplete_seconds:
            sentence = f"the order never got complete: {gap}"
            self.answers.reply(sender, note, state.FAILED, sentence)
            return
        note.state, note.gap, note.reason = (
            state.WAITING,
            gap,
            f"the order is not complete: {gap}",
        )
        note.aside_until = time.time() + self.settings.look_seconds
        self.book.keep(note)

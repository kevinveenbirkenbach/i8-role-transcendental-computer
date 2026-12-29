import time
from datetime import UTC, datetime

from transcendental_computer.machine.box import ComputerFault, OrderFailed
from transcendental_computer.machine.maker import Busy, Maker, MakeRoom
from transcendental_computer.orders import note as state
from transcendental_computer.orders.answers import Answer, Answers, never, say
from transcendental_computer.orders.kind import Refused, offer
from transcendental_computer.orders.line import line
from transcendental_computer.orders.note import Note
from transcendental_computer.orders.order import (
    CANCEL,
    READY,
    Cancelled,
    Incomplete,
    listing,
)
from transcendental_computer.orders.result import ended
from transcendental_computer.orders.room import Room
from transcendental_computer.orders.safe import Folder
from transcendental_computer.senders import KINDS, ORDERS, RESULTS, is_order

NOTICE = "notice.json"
CANCELLED = "the sender cancelled the order"
NO_ROOM = "the disk of the big computer was full for too long, and of all waiting orders this one took most of it"
FULL = "the results of this sender are too large together, it goes on when old ones are deleted"


class Station:
    def __init__(self, computer, senders, kinds, book):
        """
        Args:
            computer: that does the work, with its settings.
            senders: gives all senders of this moment.
            kinds: all kinds of work, by name.
            book: the notes about all orders.
        """
        self.computer, self.settings = computer, computer.settings
        self.senders, self.book, self.offer = senders, book, offer(kinds, self.settings)
        self.answers = Answers(self.settings, book)
        self.maker, self.room = Maker(computer, kinds, book, self), Room(computer)
        self.running, self.cancelled, self.busy = None, False, ""
        self.next_look, self.troubles, self.handing_over = 0, {}, False

    def pulse(self):
        """Returns: whether the running order was cancelled; looks at all senders when it is time for that."""
        if time.monotonic() >= self.next_look:
            self.look()
        return self.cancelled

    def look(self):
        senders = {each.name: each for each in self.senders()}
        for name in self.book.senders() - senders.keys():
            for note in self.book.of(name):
                self.leave(note)
        for sender in senders.values():
            self.guarded(sender, self.look_at, sender)
        for place, (name, order) in enumerate(line(self.book, self.running), start=1):
            note = self.book.notes[name, order]
            more = {"place": place, "sentence": self.why(note, place)}
            self.guarded(senders[name], self.answers.tell, senders[name], note, more)
        self.show_running(senders)
        self.next_look = time.monotonic() + self.settings.look_seconds

    def show_running(self, senders):
        """
        Args:
            senders: all of this moment, by name. While a result is handed over its status is left alone.
        """
        note = self.running
        told = note and note.state == state.RUNNING and not self.handing_over
        if told and note.sender in senders:
            sentence = "the big computer cools down" if self.computer.too_hot() else ""
            more = {"percent": self.maker.percent(), "sentence": sentence}
            sender = senders[note.sender]
            self.guarded(sender, self.answers.tell, sender, note, more)

    def why(self, note, place):
        """
        Args:
            note: of an order that waits.
            place: in the line.

        Returns:
            Why it waits, as a sentence.
        """
        if note.reason:
            return note.reason
        if self.busy:
            return f"the big computer is busy: {self.busy}{note.lost}"
        before = place - 1 + (self.running is not None)
        turn = f"orders before this one: {before}" if before else "it is the next one"
        return f"{turn}{note.lost}"

    def others(self):
        """Returns: whether an order of another sender could begin now."""
        self.look()
        return any(
            name != self.running.sender and self.may_begin(self.book.notes[name, order])
            for name, order in line(self.book, self.running)
        )

    def may_begin(self, note):
        """
        Args:
            note: of an order that waits. It rests after a fault, and while its sender fills too much of the disk.

        Returns:
            Whether it could be worked on now.
        """
        others = (each for each in self.book.of(note.sender) if each is not note)
        full = sum(each.made for each in others) > self.settings.sender_bytes
        if full or note.reason == FULL:
            note.reason = FULL if full else ""
        return not full and note.aside_until <= time.time()

    def guarded(self, sender, work, *words):
        """
        Args:
            sender: whose folder is used; a fault in it is said once and never reaches the others.
            work: uses it.
            words: for work.
        """
        key = (sender.name, work.__name__)
        try:
            work(*words)
        except (OSError, ValueError, RecursionError) as error:
            if self.troubles.get(key) != str(error):
                say(f"the folder of {sender.name} cannot be used: {error}")
            self.troubles[key] = str(error)
        else:
            self.troubles.pop(key, None)

    def leave(self, note):
        """
        Args:
            note: of an order that is not there any more, or whose sender was removed.
        """
        if note is self.running:
            self.cancelled = True
        else:
            self.answers.forget(note)

    def look_at(self, sender):
        with (
            Folder.at(sender.folder) as home,
            home.below(ORDERS) as orders,
            home.below(RESULTS) as results,
        ):
            self.answers.once((sender.name, KINDS), home, KINDS, self.offer)
            for note in self.book.of(sender.name):
                self.look_after(note, orders, results)
            for name in self.usable(sender, home, orders.names()):
                if orders.is_folder(name):
                    with orders.below(name) as order:
                        self.look_at_order(sender, name, order, results)

    def usable(self, sender, home, names):
        """
        Args:
            sender: whose folder it is; hears about names that are left out.
            home: the folder, open.
            names: of everything among the orders.

        Returns:
            The names that count now: the known ones and as many new ones as there is room for.
        """
        known = {note.order for note in self.book.of(sender.name)}
        fresh = [name for name in names if name not in known]
        good = [name for name in fresh if is_order(name)]
        room = max(0, self.settings.sender_orders - len(known))
        self.warn(sender, home, sorted(set(fresh) - set(good)), good[room:])
        return sorted(known & set(names)) + good[:room]

    def look_after(self, note, orders, results):
        """
        Args:
            note: of an order that is known; it goes when its day has come or its folder went away.
            orders: the folder with all orders of the sender, open.
            results: the folder with all results of the sender, open.
        """
        if note.over:
            self.clear(note, orders, results)
        elif not orders.is_folder(note.order):
            self.leave(note)
            if note is not self.running:
                results.remove(note.order)

    def warn(self, sender, home, wrong, over):
        """
        Args:
            sender: whose folder it is.
            home: the folder, open.
            wrong: names that no order can have.
            over: names of orders for which there is no room.
        """
        notice = {}
        if wrong:
            notice["these names have other signs than letters, digits, - and _"] = (
                wrong[:10]
            )
        if over:
            notice[
                f"more than {self.settings.sender_orders} orders, these come later"
            ] = over[:10]
        if notice or home.has(NOTICE):
            self.answers.once((sender.name, NOTICE), home, NOTICE, notice)

    def look_at_order(self, sender, name, order, results):
        """
        Args:
            sender: who ordered.
            name: of the order.
            order: its folder, open.
            results: the folder with all results of the sender, open.
        """
        note = self.book.notes.get((sender.name, name))
        if note and note is self.running:
            self.cancelled = self.cancelled or order.has(CANCEL)
        elif not (note and note.over) and order.has(READY):
            self.look_at_waiting(sender, note, (name, order), ended(name, results))

    def look_at_waiting(self, sender, note, named, ending):
        """
        Args:
            sender: who ordered.
            note: of the order, or nothing when it is seen for the first time.
            named: the name of the order and its folder, open.
            ending: how it ended before, as its result says, or nothing.
        """
        name, order = named
        if ending:
            note = note or Note.new(sender.name, name, time.time(), 0)
            self.answers.end(note, ending, "")
            return
        note = note or self.accept(sender, name, order)
        if not note.over and order.has(CANCEL):
            self.answer(sender, note, state.CANCELLED, CANCELLED)

    def accept(self, sender, name, order):
        """
        Args:
            sender: who ordered.
            name: of an order seen for the first time.
            order: its folder, open.

        Returns:
            The new note.
        """
        note, reason = Note.new(sender.name, name, time.time(), 0), ""
        try:
            found, _ = listing(order, self.settings.order_most, "")
            note.size = sum(size for size, _ in found.values())
        except Refused as error:
            reason = str(error)
        except Incomplete as error:
            note.reason = f"the order is not complete: {error}"
        size = note.size + sum(each.size for each in self.book.of(sender.name))
        if size > self.settings.sender_bytes:
            reason = f"all orders together are larger than {self.settings.sender_bytes / 10**9:g} GB, delete old ones"
        self.book.keep(note)
        if reason:
            self.answer(sender, note, state.FAILED, reason)
        return note

    def clear(self, note, orders, results):
        """
        Args:
            note: of an order that is over; on its day it is deleted with its result.
            orders: the folder with all orders of the sender, open.
            results: the folder with all results of the sender, open.
        """
        if datetime.now(UTC).date().isoformat() < note.delete_on:
            return
        orders.remove(note.order)
        results.remove(note.order)
        self.answers.forget(note)
        say(f"{note.sender}/{note.order} is deleted")

    def turn(self):
        """Returns: whether an order got its turn."""
        self.look()
        senders = {each.name: each for each in self.senders()}
        waiting = [self.book.notes[key] for key in line(self.book, self.running)]
        waiting = [note for note in waiting if note.sender in senders]
        ready = [note for note in waiting if self.may_begin(note)]
        if self.end_blocker(senders, waiting, ready):
            return True
        for note in ready:
            self.busy = self.computer.wait()
            if self.busy:
                return False
            self.attempt(senders[note.sender], note)
            return True
        self.busy = ""
        return False

    def end_blocker(self, senders, waiting, ready):
        """
        Args:
            senders: by name.
            waiting: notes of all orders in the line.
            ready: those of them that could begin now.

        Returns:
            Whether an order ended because it kept the others from the disk.
        """
        for note in self.room.blockers(waiting, ready):
            self.answer(senders[note.sender], note, state.FAILED, NO_ROOM)
            if note.over:
                return True
        return False

    def attempt(self, sender, note):
        """
        Args:
            sender: who ordered.
            note: of the order that has its turn. Should this program die now, others get their turn first.
        """
        self.running, self.cancelled, self.handing_over = note, False, False
        note.aside_until = time.time() + self.settings.fault_seconds
        self.book.keep(note)
        try:
            self.serve(sender, note)
        except (Refused, OrderFailed) as error:
            self.answer(sender, note, state.FAILED, str(error))
        except Cancelled:
            self.cancel(sender, note)
        except (Busy, MakeRoom) as error:
            self.busy = str(error)
            self.pause(note)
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
        except SystemExit:
            self.pause(note)
            raise
        finally:
            self.running = None

    def serve(self, sender, note):
        kind, paper = self.maker.fetch(sender, note)
        note.state, note.reason, note.started = state.RUNNING, "", time.time()
        note.gap, note.gap_since = "", 0
        self.book.keep(note)
        self.answers.tell(sender, note, {"percent": 0})
        report, files = self.maker.make(note, kind, paper)
        answer, self.handing_over = Answer(state.DONE, "", report, files), True
        self.answers.give(sender, note, answer, self.pulse)

    def answer(self, sender, note, ending, sentence):
        try:
            self.answers.give(sender, note, Answer(ending, sentence, {}, []), never)
        except OSError as error:
            say(f"{note.sender}/{note.order} gets its answer later: {error}")
            note.state = state.WAITING
            self.book.keep(note)

    def pause(self, note):
        note.state, note.reason, note.aside_until = state.WAITING, "", 0
        self.book.keep(note)

    def cancel(self, sender, note):
        if any(each.name == sender.name for each in self.senders()):
            self.answer(sender, note, state.CANCELLED, CANCELLED)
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
            self.answer(
                sender, note, state.FAILED, f"the order never got complete: {gap}"
            )
            return
        note.state, note.gap, note.reason = (
            state.WAITING,
            gap,
            f"the order is not complete: {gap}",
        )
        note.aside_until = time.time() + self.settings.look_seconds
        self.book.keep(note)

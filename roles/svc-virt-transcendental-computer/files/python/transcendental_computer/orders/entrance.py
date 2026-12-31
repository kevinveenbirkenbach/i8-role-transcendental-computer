import time
from datetime import UTC, datetime

from transcendental_computer.orders import note as state
from transcendental_computer.orders.answers import say
from transcendental_computer.orders.kind import Refused, offer
from transcendental_computer.orders.note import Note
from transcendental_computer.orders.order import (
    CANCEL,
    READY,
    Incomplete,
    kind_in,
    listing,
)
from transcendental_computer.orders.result import ended
from transcendental_computer.orders.safe import Folder
from transcendental_computer.senders import KINDS, ORDERS, RESULTS, is_order

NOTICE = "notice.json"
CANCELLED = "the sender cancelled the order"


class Entrance:
    def __init__(self, maker, answers):
        """
        Args:
            maker: knows the settings, the notes, the kinds of each sender and what is worked on now.
            answers: go to the senders.
        """
        self.maker, self.answers = maker, answers
        self.computer, self.book, self.works = maker.computer, maker.book, maker.works

    def leave(self, note):
        """
        Args:
            note: of an order that is not there any more, or whose sender was removed.
        """
        if work := self.works.of(note):
            work.cancel()
        else:
            self.answers.forget(note)

    def look_at(self, sender):
        with (
            Folder.at(sender.folder) as home,
            home.below(ORDERS) as orders,
            home.below(RESULTS) as results,
        ):
            kinds = offer(self.maker.kinds_of(sender), self.computer.settings)
            self.answers.once((sender.name, KINDS), home, KINDS, kinds)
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
        room = max(0, self.computer.settings.sender_orders - len(known))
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
            if not self.works.of(note):
                results.remove(note.order)

    def warn(self, sender, home, wrong, over):
        """
        Args:
            sender: whose folder it is.
            home: the folder, open.
            wrong: names that no order can have.
            over: names of orders for which there is no room.
        """
        notice, most = {}, self.computer.settings.sender_orders
        if wrong:
            notice["these names have other signs than letters, digits, - and _"] = (
                wrong[:10]
            )
        if over:
            notice[f"more than {most} orders, these come later"] = over[:10]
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
        if note and (work := self.works.of(note)):
            if order.has(CANCEL):
                work.cancel()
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
            self.answers.reply(sender, note, state.CANCELLED, CANCELLED)

    def accept(self, sender, name, order):
        """
        Args:
            sender: who ordered.
            name: of an order seen for the first time.
            order: its folder, open.

        Returns:
            The new note.
        """
        settings = self.computer.settings
        note, reason = Note.new(sender.name, name, time.time(), 0), ""
        note.kind = kind_in(order, self.maker.kinds_of(sender))
        try:
            found, _ = listing(order, settings.order_most, "")
            note.size = sum(size for size, _ in found.values())
        except Refused as error:
            reason = str(error)
        except Incomplete as error:
            note.reason = f"the order is not complete: {error}"
        size = note.size + sum(each.size for each in self.book.of(sender.name))
        if size > settings.sender_bytes:
            reason = f"all orders together are larger than {settings.sender_bytes / 10**9:g} GB, delete old ones"
        self.book.keep(note)
        if reason:
            self.answers.reply(sender, note, state.FAILED, reason)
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

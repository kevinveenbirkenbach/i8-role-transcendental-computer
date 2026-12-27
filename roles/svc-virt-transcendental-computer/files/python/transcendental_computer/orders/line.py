from collections import Counter


def in_turn(waiting, served):
    """
    Args:
        waiting: for each sender the names of the orders that wait, the oldest first.
        served: for each sender when an order was last worked on; a missing one never had a turn.

    Returns:
        Pairs of sender and order in the order they get their turn: the senders one after the other.
    """
    turns = Counter(served)
    senders = sorted(
        (name for name in waiting if waiting[name]),
        key=lambda name: (turns[name], name),
    )
    rounds = max((len(waiting[name]) for name in senders), default=0)
    return [
        (name, waiting[name][turn])
        for turn in range(rounds)
        for name in senders
        if turn < len(waiting[name])
    ]


def line(book, running):
    """
    Args:
        book: the notes about all orders.
        running: the note of the order that is worked on now, or nothing.

    Returns:
        Pairs of sender and order, the next one first.
    """
    notes = sorted(book.notes.values(), key=lambda each: (each.seen, each.order))
    waiting, served = {}, Counter()
    for note in notes:
        served[note.sender] = max(served[note.sender], note.started)
        if not note.over and note is not running:
            waiting.setdefault(note.sender, []).append(note.order)
    return in_turn(waiting, served)

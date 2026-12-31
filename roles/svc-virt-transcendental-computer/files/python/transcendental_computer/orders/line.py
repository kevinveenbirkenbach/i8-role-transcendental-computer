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


def last_served(book):
    """
    Args:
        book: the notes about all orders.

    Returns:
        For each sender when a box last began to work for it.
    """
    served = Counter()
    for note in book.notes.values():
        served[note.sender] = max(served[note.sender], note.started, note.served)
    return served


def line(book, running):
    """
    Args:
        book: the notes about all orders.
        running: pairs of sender and order, all that are worked on now.

    Returns:
        Pairs of sender and order, the next one first. What the owner moved goes before the others, the last one moved at the front; what the owner paused comes last.
    """
    moved, waiting, paused = [], {}, []
    for note in sorted(book.notes.values(), key=lambda each: (each.seen, each.order)):
        key, wish = (note.sender, note.order), book.wish(note)
        if note.over or key in running:
            continue
        if wish.pause:
            paused.append(key)
        elif wish.front:
            moved.append((-wish.front, key))
        else:
            waiting.setdefault(note.sender, []).append(note.order)
    front = [key for _, key in sorted(moved)]
    return front + in_turn(waiting, last_served(book)) + paused

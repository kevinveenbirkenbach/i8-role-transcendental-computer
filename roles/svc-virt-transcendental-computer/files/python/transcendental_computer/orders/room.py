import time


def held(note):
    """
    Args:
        note: of an order that waits.

    Returns:
        How many bytes of the disk its copy and its finished pieces take.
    """
    return note.size + note.made if note.mark else 0


class Room:
    def __init__(self, computer):
        """
        Args:
            computer: says how much of its disk is missing.
        """
        self.computer, self.since = computer, 0

    def blockers(self, notes, ready):
        """
        Args:
            notes: of all orders that wait.
            ready: those of them that could begin now.

        Returns:
            The orders of which one must go so that others can go on, the one that takes most first. None while the disk has room, for some minutes after a shortage began or an order went, when nobody else could go on, and when all copies and pieces together would not free enough.
        """
        missing, now = self.computer.disk_missing(), time.time()
        if not missing:
            self.since = 0
            return []
        self.since = self.since or now
        patient = now - self.since < self.computer.settings.fault_seconds
        if patient or sum(map(held, notes)) < missing:
            return []
        most = sorted(filter(held, notes), key=held, reverse=True)
        if all(note is most[0] for note in ready):
            return []
        self.since = now
        return most

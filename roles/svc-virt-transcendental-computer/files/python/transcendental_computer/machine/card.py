import json
import re
import shutil
import subprocess
import time

from transcendental_computer.machine.box import docker

ASK = (
    "nvidia-smi",
    "--query-gpu=utilization.gpu,memory.free",
    "--format=csv,noheader,nounits",
)
PATIENCE, REST = 10, 600


class Card:
    def __init__(self):
        self.client, self.until = None, 0

    def hangs(self):
        """
        Returns:
            Whether an earlier question has no answer yet. One that ended meanwhile is too old to count.
        """
        if self.client is None:
            return False
        if self.client.poll() is None:
            return True
        self.client.stdout.close()
        self.client = None
        return False

    def answer(self):
        """
        Returns:
            How busy the graphics card is and how much of its memory is free, or nothing without a card. One that does not answer in time counts as none for the next ten minutes, and longer as long as that question has no end. So the boxes wait for a slow card once in this time at most.
        """
        rests = time.monotonic() < self.until
        if rests or not shutil.which(ASK[0]) or self.hangs():
            return None
        self.client = subprocess.Popen(
            ASK,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        try:
            said, _ = self.client.communicate(timeout=PATIENCE)
        except subprocess.TimeoutExpired:
            self.until = time.monotonic() + REST
            return None
        good, self.client = not self.client.returncode, None
        found = re.match(r"\s*(\d+), *(\d+)\s*$", said, re.MULTILINE)
        return (int(found[1]), int(found[2])) if good and found else None


CARD = Card()


def card_answer():
    return CARD.answer()


def has_card():
    """Returns: whether a box can get a graphics card on this computer."""
    if card_answer() is None:
        return False
    answer = docker("info", "--format={{json .}}")
    said = (
        json.loads(answer.stdout)
        if not answer.returncode and answer.stdout.strip()
        else {}
    )
    devices = [each.get("ID", "") for each in said.get("DiscoveredDevices") or []]
    return "nvidia" in (said.get("Runtimes") or {}) or any(
        each.startswith("nvidia.com/gpu") for each in devices
    )


def card_busy(checks, most):
    """
    Args:
        checks: name what must be free; a missing one is not looked at.
        most: the check that says how busy the card may be.

    Returns:
        Why the graphics card has no room for work, or nothing.
    """
    if not checks.keys() & {most, "card_megabytes"}:
        return ""
    answer = card_answer()
    if answer is None:
        return ""
    used, free = answer
    too_busy = most in checks and used > checks[most]
    too_full = "card_megabytes" in checks and free < checks["card_megabytes"]
    return (
        f"the graphics card is busy ({used} % used, {free} MB free)"
        if too_busy or too_full
        else ""
    )

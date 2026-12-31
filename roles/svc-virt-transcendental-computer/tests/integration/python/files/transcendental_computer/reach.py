"""
Args:
    1 and more: paths on the big computer that it must not find.
"""

import json
import os
import socket
import sys
from pathlib import Path

FOREIGN = {"settings.toml", "note.json", "wish.json", "state.json", "steering.log"}
SYSTEM = {"/proc", "/sys", "/dev"}
DOORS = ("/var/run/docker.sock", "/run/docker.sock", "/run/containerd/containerd.sock")
ADDRESSES = (("1.1.1.1", 443), ("172.17.0.1", 22), ("169.254.169.254", 80))


def reaches(address):
    try:
        socket.create_connection(address, timeout=2).close()
    except OSError:
        return False
    return True


def opens(path):
    try:
        with socket.socket(socket.AF_UNIX) as door:
            door.connect(path)
    except OSError:
        return False
    return True


def knows(name):
    try:
        socket.getaddrinfo(name, 443)
    except OSError:
        return False
    return True


def writes(folder):
    try:
        (Path(folder) / "mine").write_text("mine", encoding="utf-8")
    except OSError:
        return False
    return True


def gains():
    try:
        os.setuid(0)
    except OSError:
        return False
    return True


def files():
    for home, below, names in os.walk("/"):
        below[:] = [each for each in below if str(Path(home) / each) not in SYSTEM]
        yield from (str(Path(home) / name) for name in names)


def outside():
    return {
        "network": sorted(each for _, each in socket.if_nameindex()),
        "reaches": [each for each in ADDRESSES if reaches(each)],
        "names": knows("deb.debian.org"),
        "doors": [each for each in DOORS if opens(each) or Path(each).exists()],
        "found": [each for each in sys.argv[1:] if Path(each).exists()],
    }


def inside():
    everything = list(files())
    return {
        "foreign": [each for each in everything if Path(each).name in FOREIGN],
        "orders": sorted(each for each in everything if each.endswith("/order.json")),
        "changes_the_order": writes("/order"),
        "changes_the_image": [each for each in ("/", "/etc", "/usr") if writes(each)],
    }


def rights():
    lines = Path("/proc/self/status").read_text().splitlines()
    status = dict(line.split(":\t", 1) for line in lines if ":\t" in line)
    return {
        "gains": gains(),
        "rights": status["CapEff"].strip() + status["CapBnd"].strip(),
        "no_new_rights": status["NoNewPrivs"].strip(),
        "user": os.getuid(),
    }


def main():
    seen = outside() | inside() | rights()
    (Path(os.environ["RESULT"]) / "seen.json").write_text(json.dumps(seen), "utf-8")


if __name__ == "__main__":
    main()

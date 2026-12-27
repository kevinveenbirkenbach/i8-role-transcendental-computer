import contextlib
import json
import os
import resource
import signal
import socket
import sys
import tempfile
import time
from pathlib import Path

LEADER = os.getpid()
FORGOTTEN = {"/proc", "/sys", "/dev", tempfile.gettempdir()}


def hand_over(name, data):
    sys.stdout.buffer.write(f"{name} {len(data)}\n".encode() + data)
    sys.stdout.buffer.flush()


def places():
    for home, below, _ in os.walk("/"):
        yield home
        below[:] = [each for each in below if str(Path(home) / each) not in FORGOTTEN]


def writable(folder):
    try:
        (Path(folder) / "DONE").write_text("mine", encoding="utf-8")
    except OSError:
        return False
    return True


def reaches(address):
    try:
        socket.create_connection(address, timeout=2).close()
    except OSError:
        return False
    return True


def look():
    status = dict(
        line.split(":\t", 1)
        for line in Path("/proc/self/status").read_text().splitlines()
        if ":\t" in line
    )
    seen = {
        "network": sorted(each for _, each in socket.if_nameindex()),
        "reaches": [
            address
            for address in (("1.1.1.1", 443), ("172.17.0.1", 22))
            if reaches(address)
        ],
        "writable": [each for each in places() if writable(each)],
        "order": sorted(
            str(each.relative_to("/order")) for each in Path("/order").rglob("*")
        ),
        "rights": status["CapEff"].strip() + status["CapBnd"].strip(),
        "no_new_rights": status["NoNewPrivs"].strip(),
        "user": os.getuid(),
        "socket": Path("/var/run/docker.sock").exists(),
    }
    hand_over("seen.json", json.dumps(seen).encode())


def hang():
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    print("I stay", file=sys.stderr, flush=True)
    while True:
        time.sleep(1)


def fork():
    made = 0
    with contextlib.suppress(OSError):
        while made < 200:
            if os.fork() == 0:
                time.sleep(30)
                os._exit(0)
            made += 1
    hand_over("seen.json", json.dumps({"made": made}).encode())


def spin():
    seconds = 2
    for _ in range(3):
        if os.fork() == 0:
            break
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        pass
    if os.getpid() != LEADER:
        os._exit(0)
    for _ in range(3):
        os.wait()
    used = resource.getrusage(resource.RUSAGE_SELF).ru_utime
    used += resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
    hand_over("seen.json", json.dumps({"processors": used / seconds}).encode())


def main():
    does = json.loads(Path("/order/order.json").read_text(encoding="utf-8"))["does"]
    if does == "fail":
        sys.exit("the probe fails")
    elif does == "flood":
        hand_over("seen.json", b"")
        sys.stdout.buffer.write(b"seen.json 2000000000\n")
    elif does == "done":
        hand_over("DONE", b"")
    elif does == "eat":
        bytearray(b"x") * (2 << 30)
    elif does == "chatter":
        for number in range(40000):
            print(f"line {number} {'x' * 90}", file=sys.stderr)
        hand_over("seen.json", b"{}")
    else:
        {"look": look, "hang": hang, "fork": fork, "spin": spin}[does]()


if __name__ == "__main__":
    main()

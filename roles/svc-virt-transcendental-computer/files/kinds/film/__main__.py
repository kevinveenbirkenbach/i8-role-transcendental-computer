import contextlib
import functools
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from browser import Browser, PageError
from drawing import picture, steady

ORDER, PIECES, COUNT = (
    Path("/order"),
    Path("/pieces"),
    Path(tempfile.gettempdir()) / "count",
)
LOADED, READY, CARD = (
    (Path(__file__).parent / "asks" / f"{name}.js").read_text(encoding="utf-8")
    for name in ("loaded", "ready", "card")
)
PATIENCE, BLOCK, OUT = 120, 1 << 20, threading.Lock()
ENCODER = ("ffmpeg", "-nostdin", "-loglevel", "error")
COLOURS = ("-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709")
FILTER = "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"


class Pages(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *words):
        pass


def hand_over(name, stream):
    """
    Args:
        name: of the file outside of this box.
        stream: its content.
    """
    while block := stream.read(BLOCK):
        send(f"{name} {len(block)}\n".encode() + block)


def send(data):
    with OUT:
        sys.stdout.buffer.write(data)
        sys.stdout.buffer.flush()


def say_progress(share):
    send(f"progress {int(100 * share)}\n".encode())


def encode(words, name, feed):
    """
    Args:
        words: for the encoder, which reads from its input and writes to its output.
        name: of the file outside of this box.
        feed: gets the input of the encoder and fills it.
    """
    with subprocess.Popen(
        [*ENCODER, *words], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as encoder:
        out = threading.Thread(target=hand_over, args=(name, encoder.stdout))
        out.start()
        try:
            with contextlib.suppress(BrokenPipeError):
                feed(encoder.stdin)
        finally:
            encoder.stdin.close()
            out.join()
    if encoder.returncode:
        raise PageError("the pictures did not become a film")


def serve():
    """
    Returns:
        The address under which the page finds its own files, in this box only.
    """
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Pages, directory=ORDER)
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}/"


def load(browser, address):
    browser.order("Page.navigate", url=address)
    end = time.monotonic() + PATIENCE
    while browser.ask(LOADED) is not True:
        if time.monotonic() > end:
            raise PageError(f"window.frame was not there after {PATIENCE} seconds")
        time.sleep(0.2)
    browser.ask(READY)


def piece(paper, before, many):
    """
    Args:
        paper: the values of the order.
        before: how many pictures lie before this piece.
        many: how many pictures it has.
    """
    size, card = (paper["width"], paper["height"]), os.environ["CARD"] == "yes"
    browser = Browser(card, *size)
    drawn_by = browser.ask(CARD)
    print(f"drawn by {drawn_by}", file=sys.stderr)
    if card and "NVIDIA" not in str(drawn_by):
        raise PageError("the page does not reach the graphics card")
    load(browser, serve() + paper["page"])
    first = paper["first_picture"] + before
    words = [
        "-f",
        "image2pipe",
        "-c:v",
        "png",
        "-framerate",
        str(paper["pictures_per_second"]),
        "-i",
        "pipe:0",
        "-vf",
        FILTER,
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "12",
        "-bf",
        "0",
        *COLOURS,
        "-f",
        "h264",
        "pipe:1",
    ]

    drawn = steady if card else picture

    def draw(stream):
        for number in range(first, first + many):
            stream.write(drawn(browser, number, size))
            say_progress((number - first + 1) / many)

    encode(words, "piece.h264", draw)
    browser.close()


def make(paper):
    """
    Args:
        paper: the values of the order. All pieces become one film.
    """
    words = [
        "-progress",
        str(COUNT),
        "-f",
        "h264",
        "-framerate",
        str(paper["pictures_per_second"]),
        "-i",
        "pipe:0",
        "-c",
        "copy",
        "-movflags",
        "frag_keyframe+empty_moov",
        "-f",
        "mp4",
        "pipe:1",
    ]

    def join(stream):
        for each in sorted(PIECES.glob("*/piece.h264")):
            with each.open("rb") as part:
                shutil.copyfileobj(part, stream)

    encode(words, "film.mp4", join)
    found = int(re.findall(r"^frame=(\d+)$", COUNT.read_text(), re.MULTILINE)[-1])
    if found != paper["pictures"]:
        raise PageError(f"the film has {found} pictures instead of {paper['pictures']}")


def main(words):
    paper = json.loads((ORDER / "order.json").read_text(encoding="utf-8"))
    try:
        if words[0] == "piece":
            piece(paper, *map(int, words[1:]))
        else:
            make(paper)
    except PageError as error:
        print(" ".join(str(error).split())[:300], file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

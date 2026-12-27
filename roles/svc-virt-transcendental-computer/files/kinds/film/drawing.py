import base64
import re
import struct
import subprocess
import tempfile
from pathlib import Path

from browser import PageError

START, PNG = "data:image/png;base64,", b"\x89PNG\r\n\x1a\n"
ADDED = "format=rgb24,colorchannelmixer=1:1:1:0:1:1:1:0:1:1:1:0,format=gray"
HIGHEST = "signalstats,metadata=print:key=lavfi.signalstats.YMAX:file=-"
APART = f"blend=all_mode=difference,{ADDED},{HIGHEST}"
ROUNDING = 30


def picture(browser, number, size):
    """
    Args:
        browser: with the page loaded.
        number: of the picture.
        size: width and height it must have.

    Returns:
        The picture as PNG.
    """
    answer = browser.ask(f"window.frame({number})")
    if not isinstance(answer, str) or not answer.startswith(START):
        raise PageError(f"window.frame({number}) gave no PNG data URL")
    try:
        raw = base64.b64decode(answer[len(START) :], validate=True)
    except ValueError as error:
        raise PageError(f"picture {number} is no base64") from error
    if raw[:8] != PNG or raw[16:24] != struct.pack(">II", *size):
        raise PageError(f"picture {number} is no PNG of {size[0]} x {size[1]}")
    return raw


def gap(one, two):
    """
    Args:
        one: a picture as PNG.
        two: another PNG of the same size.

    Returns:
        How far the most different point lies apart, red, green and blue added up,
        255 at most.
    """
    with tempfile.TemporaryDirectory() as place:
        files = [Path(place) / name for name in ("one.png", "two.png")]
        for file, raw in zip(files, (one, two), strict=True):
            file.write_bytes(raw)
        words = ["ffmpeg", "-nostdin", "-loglevel", "error"]
        words += ["-i", str(files[0]), "-i", str(files[1])]
        words += ["-filter_complex", APART, "-f", "null", "-"]
        said = subprocess.run(words, capture_output=True, text=True, check=False).stdout
    found = re.findall(r"YMAX=(\d+)$", said, re.MULTILINE)
    if not found:
        raise PageError("two pictures could not be compared")
    return int(found[-1])


def steady(browser, number, size):
    """
    Args:
        browser: with the page loaded.
        number: of the picture.
        size: width and height it must have.

    Returns:
        The picture, when a second drawing of it looks the same.
    """
    raw, again = (picture(browser, number, size) for _ in range(2))
    if raw != again and gap(raw, again) > ROUNDING:
        raise PageError(f"window.frame({number}) gave two different pictures")
    return raw

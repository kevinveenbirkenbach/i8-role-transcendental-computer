import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ORDER, COUNT, BLOCK = Path("/order"), Path(tempfile.gettempdir()) / "count", 1 << 20
QUALITY = {"small": "30", "normal": "23", "high": "18"}
FORMAT = {
    "mp4": ("-movflags", "frag_keyframe+empty_moov", "-f", "mp4"),
    "mov": ("-movflags", "frag_keyframe+empty_moov", "-f", "mov"),
    "mkv": ("-f", "matroska"),
}
CARD = ("-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq")
PROCESSOR = ("-c:v", "libx264", "-preset", "medium", "-crf")


def words_for(paper, card):
    """
    Args:
        paper: the values of the order, every one checked.
        card: whether the graphics card packs the pictures.

    Returns:
        What the video program is told.
    """
    start, end = paper.get("start"), paper.get("end")
    return [
        "ffmpeg",
        "-nostdin",
        "-loglevel",
        "error",
        "-progress",
        str(COUNT),
        "-protocol_whitelist",
        "file,pipe",
        *(["-ss", f"{start:.6f}"] if start is not None else []),
        *(["-to", f"{end:.6f}"] if end is not None else []),
        "-i",
        str(ORDER / paper["video"]),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-sn",
        "-dn",
        "-vf",
        f"scale=-2:{paper['height']},format=yuv420p",
        *(CARD if card else PROCESSOR),
        QUALITY[paper["quality"]],
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        *FORMAT[paper["format"]],
        "pipe:1",
    ]


def length(paper):
    """
    Args:
        paper: the values of the order.

    Returns:
        How many seconds the result has, or nothing when the video does not say how long it is.
    """
    words = [
        "ffprobe",
        "-v",
        "error",
        "-protocol_whitelist",
        "file,pipe",
        "-show_entries",
        "format=duration",
        "-of",
        "csv=p=0",
    ]
    said = subprocess.run(
        [*words, str(ORDER / paper["video"])],
        stdout=subprocess.PIPE,
        text=True,
        check=False,
    ).stdout.strip()
    whole = float(said) if re.fullmatch(r"\d+(\.\d+)?", said) else 0
    span = {"start": 0, "end": whole} | paper
    end = min(span["end"], whole) if whole else span["end"]
    return max(0, end - span["start"])


def percent(seconds):
    """
    Args:
        seconds: how long the result will be.

    Returns:
        How much of it is done.
    """
    done = re.findall(
        r"^out_time_us=(\d+)$",
        COUNT.read_text() if COUNT.exists() else "",
        re.MULTILINE,
    )
    return min(100, int(int(done[-1]) / 10_000 / seconds)) if done and seconds else 0


def main():
    """Returns: the exit code."""
    paper = json.loads((ORDER / "order.json").read_text(encoding="utf-8"))
    name, seconds = f"video.{paper['format']}", length(paper)
    with subprocess.Popen(
        words_for(paper, os.environ["CARD"] == "yes"), stdout=subprocess.PIPE
    ) as program:
        while block := program.stdout.read(BLOCK):
            sys.stdout.buffer.write(
                f"{name} {len(block)}\n".encode()
                + block
                + f"progress {percent(seconds)}\n".encode()
            )
            sys.stdout.buffer.flush()
    if program.returncode:
        return 3
    if not any(map(int, re.findall(r"^frame=(\d+)$", COUNT.read_text(), re.MULTILINE))):
        print(
            "there is no picture between start and end; choose a start before the end of the video",
            file=sys.stderr,
        )
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())

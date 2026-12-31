import filecmp
import os
import re
import shutil
import subprocess
from pathlib import Path

from transcendental_computer import settings_text
from transcendental_computer.machine.box import ComputerFault, docker
from transcendental_computer.orders.kind import read_all
from transcendental_computer.settings import FILE, SettingsError, load

PROGRAM = Path("/usr/local/lib/transcendental-computer")
COMMAND = Path("/usr/local/bin/transcendental-computer")
SERVICE = "transcendental-computer.service"
UNIT = Path("/etc/systemd/system") / SERVICE
RELEASE, DEVICES = Path("/etc/os-release"), Path("/sys/bus/pci/devices")
PARTS = ("python", "kinds", "sender", "LICENSE-walle.txt")
NVIDIA, SCREEN = "0x10de", "0x03"
CACHE, LABEL = "__pycache__", "transcendental-computer"
WAYS = {
    "docker": {
        "arch": "pacman -S docker docker-buildx && systemctl enable --now docker",
        "debian": "apt install docker.io && systemctl enable --now docker",
        "": "see https://docs.docker.com/engine/install/",
    },
    "rsync": {
        "arch": "pacman -S rsync",
        "debian": "apt install rsync",
        "": "install the package rsync",
    },
    "openssh": {
        "arch": "pacman -S openssh && systemctl enable --now sshd",
        "debian": "apt install openssh-server",
        "": "install the package of the SSH server",
    },
    "toolkit": {
        "arch": "pacman -S nvidia-container-toolkit && nvidia-ctk runtime configure --runtime=docker && systemctl restart docker",
        "": "see https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html",
    },
}


class Missing(Exception):
    pass


def family(text):
    """
    Args:
        text: what /etc/os-release says.

    Returns:
        Whether the system installs like Arch or like Debian, or nothing for another one.
    """
    words = re.findall(r"^ID(?:_LIKE)?=(.*)$", text, re.MULTILINE)
    names = " ".join(words).replace('"', "").split()
    return next((name for name in ("arch", "debian") if name in names), "")


def how(thing, release):
    """
    Args:
        thing: that is missing.
        release: the file that names the system.

    Returns:
        How to install it here, as a sentence.
    """
    system = family(release.read_text(encoding="utf-8")) if release.exists() else ""
    ways = WAYS[thing]
    return f"Install it as root: {ways[system if system in ways else '']}"


def nvidia(devices):
    """
    Args:
        devices: the folder in which the kernel lists what is plugged in.

    Returns:
        Whether an NVIDIA graphics card is among it.
    """
    for vendor in devices.glob("*/vendor"):
        kind = vendor.with_name("class").read_text(encoding="utf-8")
        if vendor.read_text(encoding="utf-8").strip() == NVIDIA and kind.startswith(
            SCREEN
        ):
            return True
    return False


def look_for_needs(devices, release):
    """
    Args:
        devices: the folder in which the kernel lists what is plugged in.
        release: the file that names the system.

    Returns:
        What does not stop the installation, one sentence each.
    """
    if not shutil.which("docker"):
        raise Missing(f"Docker is missing. {how('docker', release)}")
    if docker("info").returncode:
        raise Missing(
            "Docker does not answer. Start it as root: systemctl enable --now docker"
        )
    if not shutil.which("rsync") or not shutil.which("rrsync"):
        raise Missing(
            f"rsync with its helper rrsync is missing. {how('rsync', release)}"
        )
    if nvidia(devices) and not shutil.which("nvidia-ctk"):
        return [
            f"The NVIDIA Container Toolkit is missing, so all work runs on the processor. {how('toolkit', release)}"
        ]
    return []


def same(here, there):
    """
    Args:
        here: a file or a folder.
        there: another one.

    Returns:
        Whether both hold the same.
    """
    if here.is_dir():
        names, others = (
            ({each.name for each in side.iterdir()} if side.is_dir() else set())
            - {CACHE}
            for side in (here, there)
        )
        return names == others and all(
            same(here / name, there / name) for name in names
        )
    return there.is_file() and filecmp.cmp(here, there, shallow=False)


def place(here, there, mode):
    """
    Args:
        here: a file or a folder of this repository.
        there: where it belongs.
        mode: the rights of its files.
    """
    if same(here, there):
        return
    if here.is_dir():
        shutil.rmtree(there, ignore_errors=True)
        shutil.copytree(here, there, ignore=shutil.ignore_patterns(CACHE))
        for each in [there, *there.rglob("*")]:
            each.chmod(0o755 if each.is_dir() else mode)
    else:
        there.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(here, there)
        there.chmod(mode)


def run(*words):
    if subprocess.run(words, check=False).returncode:
        raise Missing(f"this command failed: {' '.join(words)}")


def install(home, source):
    """
    Args:
        home: gets the settings.
        source: the folder this repository holds for the installation.

    Returns:
        The exit code.
    """
    if os.geteuid():
        raise Missing("the installer needs root. Put sudo in front of the command")
    hints = look_for_needs(DEVICES, RELEASE)
    os.umask(0o022)
    if not (home / FILE).exists():
        place(source / FILE, home / FILE, 0o644)
        print(f"OK: the settings lie in {home / FILE}")
    renew_settings(home / FILE, source / FILE)
    settings = load(home)
    settings.claim()
    settings.work.mkdir(mode=0o700, parents=True, exist_ok=True)
    settings.senders.mkdir(mode=0o711, exist_ok=True)
    places = [(source / part, PROGRAM / part, 0o644) for part in PARTS]
    places += [
        (source / "system/command.sh", COMMAND, 0o755),
        (source / "system/unit.service", UNIT, 0o644),
    ]
    there = all(same(here, there) for here, there, _ in places)
    changed = not (there and works_in(settings.folder))
    if changed:
        (PROGRAM / FILE).unlink(missing_ok=True)
    for each in places:
        place(*each)
    build(PROGRAM / "kinds")
    if changed:
        run("systemctl", "daemon-reload")
        run("systemctl", "enable", SERVICE)
        run("systemctl", "restart", SERVICE)
        place(home / FILE, PROGRAM / FILE, 0o644)
    else:
        run("systemctl", "enable", "--now", SERVICE)
    for hint in hints:
        print(f"NOTE: {hint}")
    print(
        f"OK: {'installed' if changed else 'nothing changed'}, the computer works for others. First order: transcendental-computer try film"
    )
    return 0


def works_in(folder):
    """
    Args:
        folder: of the settings.

    Returns:
        Whether the program was started with this folder. It reads all other settings again while it works.
    """
    try:
        return load(PROGRAM).folder == folder
    except SettingsError:
        return False


def renew_settings(path, shipped):
    """
    Args:
        path: the settings of the owner. What is new in this version comes to them, and what the owner wrote stays.
        shipped: the settings that come with this version.
    """
    with settings_text.held(path.parent):
        try:
            text, names = settings_text.complete(
                settings_text.read(path), settings_text.read(shipped)
            )
        except (ValueError, settings_text.NotChanged) as error:
            raise SettingsError(
                f"{path} cannot be brought up to date: {error}"
            ) from error
        if names:
            settings_text.write(path, text)
            print(f"NOTE: {path} has these new settings now: {', '.join(names)}")


def with_own_image(kinds):
    """
    Args:
        kinds: the folder with all kinds of work.

    Returns:
        Those whose image this program makes. An image the owner named is never built, renewed or removed.
    """
    return [kind for kind in read_all(kinds).values() if not kind.asks_owner]


def build(kinds, *more):
    """
    Args:
        kinds: the folder with all kinds of work.
        more: words for docker, for example that nothing of an earlier image is used.
    """
    for kind in with_own_image(kinds):
        print(
            f"The image for {kind.name} is made, the first time takes some minutes.",
            flush=True,
        )
        old = image_of(kind)
        label = f"--label={LABEL}"
        way = ("--tag", kind.image, str(kinds / kind.name))
        run("docker", "build", "--quiet", label, *more, *way)
        if old and old != image_of(kind):
            docker("image", "rm", old)
    prune()


def image_of(kind):
    """
    Args:
        kind: of work.

    Returns:
        The number of its image, or nothing when it has none.
    """
    return docker("image", "inspect", "--format={{.Id}}", kind.image).stdout.strip()


def prune():
    docker("image", "prune", "--force", f"--filter=label={LABEL}")


def renew():
    """Returns: the exit code; all images are made anew, with the newest repaired programs in them."""
    build(PROGRAM / "kinds", "--no-cache")
    print("OK: every new box uses the new images")
    return 0


def uninstall(home, settings, senders):
    """
    Args:
        home: the folder of the settings.
        settings: of this computer.
        senders: all senders of this computer.

    Returns:
        The exit code.
    """
    if os.geteuid():
        raise Missing("this needs root. Put sudo in front of the command")
    subprocess.run(["systemctl", "disable", "--now", SERVICE], check=False)
    places = []
    for sender in senders.all():
        senders.remove(sender.name)
        places.append(sender.folder)
    try:
        for kind in with_own_image(PROGRAM / "kinds"):
            docker("image", "rm", "--force", kind.image)
        prune()
    except ComputerFault as error:
        print(f"NOTE: the images stay: {error}")
    if settings.owned:
        shutil.rmtree(settings.work, ignore_errors=True)
    else:
        print(f"NOTE: {settings.folder} is not from this program and stays as it is")
    for path in (PROGRAM, home):
        shutil.rmtree(path, ignore_errors=True)
    for path in (UNIT, COMMAND):
        path.unlink(missing_ok=True)
    subprocess.run(["systemctl", "daemon-reload"], check=False)
    print("OK: everything is removed except orders and results. They lie here:")
    if not places:
        places.append(settings.senders)
    for each in places:
        print(f"  {each}")
    return 0

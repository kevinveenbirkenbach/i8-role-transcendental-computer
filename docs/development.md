# Development

You need Python 3.11 or newer, Docker, rsync, ruff and shellcheck.

| Command | What it proves | Time |
| --- | --- | --- |
| `make lint` | the form of the code | seconds |
| `make test-unit` | line, checks, limits, status, cancelling, deletion, links, heat | seconds |
| `make test-integration` | real boxes: good, failing, hanging, cancelled, and one that wants to say it is done | a minute |
| `make test-e2e` | two senders with two keys, both cut off in the middle | half a minute |
| `make test-install CERTIFICATES=no` | fresh Debian, Ubuntu and Arch, and the tasks of the role, one after the other; `make test-install-debian CERTIFICATES=no` tries only one of `debian`, `ubuntu`, `arch` and `role` | some minutes each |

The tests with containers build the images of both kinds of work first. That takes some minutes once. In a network that looks into TLS, give the installation test its certificates in place of `no`: `CERTIFICATES=/path/to/ca.crt`.

## How it is built

| File in `files/python/transcendental_computer` | What it does |
| --- | --- |
| `station.py` | looks at all senders and gives one order its turn |
| `orders/line.py` | who is next |
| `orders/order.py`, `orders/kind.py` | copy an order and check it |
| `orders/answers.py`, `orders/result.py` | write status and results |
| `orders/note.py` | what the program remembers about each order |
| `orders/safe.py` | every step into a folder of a sender goes through it |
| `machine/maker.py` | does the work, piece by piece |
| `machine/box.py` | the locked box |
| `machine/computer.py` | memory, disk, heat and graphics card |
| `senders.py`, `door.py` | senders, their accounts and their SSH keys |
| `cli.py`, `first.py`, `installer.py` | the commands |

The program runs all the time and does one thing after the other. While a box works or a file is copied, it calls `pulse` again and again. There it looks for new orders and for `CANCEL`.

## New releases of the core

The workflow `update.yml` looks for a new release of Infinito.Nexus and opens a pull request. It needs the secret `INFINITO_ROLE_TOKEN` in this repository: a token that may push branches, change workflows and open pull requests here, and nothing else.

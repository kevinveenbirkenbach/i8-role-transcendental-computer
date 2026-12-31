# Development

You need Python 3.11 or newer, Docker, rsync, ruff and shellcheck.

| Command | What it proves | Time |
| --- | --- | --- |
| `make lint` | the form of the code | seconds |
| `make test-unit` | line, checks, limits, status, cancelling, deletion, links, heat, several boxes at once, crashes, steering, tasks | seconds |
| `make test-integration` | real boxes: good, failing, hanging, cancelled, two side by side, one that wants to say it is done, and a task that tries to get out | a minute |
| `make test-e2e` | two senders with two keys, both cut off in the middle | half a minute |
| `make test-install CERTIFICATES=no` | fresh Debian, Ubuntu and Arch, and the tasks of the role, one after the other; `make test-install-debian CERTIFICATES=no` tries only one of `debian`, `ubuntu`, `arch` and `role` | some minutes each |

The tests with containers build the images of film and video first. That takes some minutes once. In a network that looks into TLS, give the installation test its certificates in place of `no`: `CERTIFICATES=/path/to/ca.crt`.

## How it is built

| File in `files/python/transcendental_computer` | What it does |
| --- | --- |
| `station.py` | lets the orders begin, work and end |
| `orders/entrance.py` | looks into the folders of the senders: new orders, `CANCEL`, what was deleted |
| `orders/queue.py` | which order gets the next box, and whether it may begin now |
| `orders/line.py` | who is next |
| `orders/order.py`, `orders/kind.py` | copy an order and check it |
| `orders/answers.py`, `orders/result.py` | write status and results |
| `orders/note.py` | what the program remembers about each order |
| `orders/safe.py` | every step into a folder of a sender goes through it |
| `machine/maker.py` | begins the boxes of an order and takes over what they made |
| `machine/work.py` | everything about one order that is worked on: its boxes, its time, its end |
| `machine/works.py` | hears all boxes and gives each its share of the cores |
| `machine/box.py` | the locked box |
| `machine/computer.py`, `machine/heat.py`, `machine/card.py` | cores, memory, swap and disk, the heat, the graphics card |
| `senders.py`, `door.py` | senders, their accounts and their SSH keys |
| `settings.py`, `settings_text.py` | read the settings, and change one line in them |
| `steering/command.py`, `steering/limits.py` | the command for the hub, and what may be changed with it |
| `steering/state.py`, `orders/wish.py` | what the hub sees, and what the owner wants of one order |
| `cli.py`, `first.py`, `installer.py` | the commands |

The program runs all the time. The boxes work side by side, but the program itself does one thing after the other, so no two steps can get into each other. While boxes work it calls `tend` again and again, while a file is copied it calls `pulse`, which does the same. There it hears the boxes, looks for new orders and for `CANCEL`, and measures whether one more box fits.

Whatever belongs to one order stands in its own `Work` and its own note: its boxes, its time, its falls and how it ends. Nothing of it stands in the station.

### When the computer goes down

A crash is written down before it happens: as long as an order has a box, its note holds one fall more. After a start the notes say who was at work.

- One order alone: the fall is its own. After three in a row it leaves the graphics card, after three more it fails.
- Several orders: nobody knows which one it was, so none is charged. Each of them gets one box at a time and works alone until one of its boxes did its work. If the computer goes down then, it is clear who did it.
- An order that was there three times when several went down works alone to its end.

## New releases of the core

The workflow `update.yml` looks for a new release of Infinito.Nexus and opens a pull request. It needs the secret `INFINITO_ROLE_TOKEN` in this repository: a token that may push branches, change workflows and open pull requests here, and nothing else.

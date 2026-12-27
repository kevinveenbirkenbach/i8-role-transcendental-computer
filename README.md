# Transcendental Computer

A small computer, such as a Raspberry Pi, hands heavy work to your big computer and gets the finished file back. The big computer works in a locked box, so nothing that comes in can read your files or reach the internet.

```mermaid
flowchart LR
    A["🍓 Small computer<br>puts an order into its folder"] -- "SSH or Nextcloud" --> B["💻 Big computer<br>takes one order after the other"]
    B --> C["📦 Locked box<br>makes the film or the video"]
    C --> D["🎬 The result lies<br>in the folder of the small computer"]
```

It can do two kinds of work today: make a **film** out of a drawn page, and convert or cut a **video**. It uses an NVIDIA graphics card when there is one, and the processor when there is none.

## Install

On the big computer you need Linux (Debian, Ubuntu or Arch), [Docker](https://docs.docker.com/engine/install/), Python 3.11 or newer, rsync, and 30 GB of free disk space.

```bash
git clone https://github.com/kevinveenbirkenbach/i8-role-transcendental-computer.git
cd i8-role-transcendental-computer
sudo ./install.sh
```

If something is missing, the installer says what it is and how to get it. The first time takes some minutes.

## First order

```bash
sudo transcendental-computer try film
```

After a few seconds it says where your first film lies.

## Let a small computer order

[Connect a small computer](docs/small-computers.md) needs one command on each side.

## More

| You want to | Read |
| --- | --- |
| connect a small computer by SSH or Nextcloud | [Small computers](docs/small-computers.md) |
| write an order of your own | [Orders](docs/orders.md) |
| know what is safe and who can read what | [Safety](docs/safety.md) |
| change limits, or let a server work all the time | [Settings](docs/settings.md) |
| add a new kind of work | [Kinds of work](docs/kinds.md) |
| install it with Infinito.Nexus | [The role](roles/svc-virt-transcendental-computer/README.md) |
| change the program and test it | [Development](docs/development.md) |

`sudo transcendental-computer status` shows what it does now. `sudo transcendental-computer renew` brings the newest browser and video program, once a month is good. `sudo transcendental-computer uninstall` removes it and keeps all orders and results.

## Licence

[Infinito.Nexus Community License (Non-Commercial)](LICENSE). It grew out of the film station of [walle](https://github.com/kevinveenbirkenbach/walle), whose parts are under the [MIT licence](roles/svc-virt-transcendental-computer/files/LICENSE-walle.txt).

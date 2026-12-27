# Safety

## Who can read what

**The owner of the big computer can read every order and every result.** There is no encryption against them. Order nothing here that they must not see.

A sender sees only their own folder. Each sender with an SSH key has an account of their own on the big computer, and the key can do nothing but bring files into this folder and fetch them from it.

## What an order can do

An order names a kind of work and some values. It can never bring a program of its own for the big computer, or options for one. But the page of a film is a program, and a broken video can attack the program that reads it. So all work runs in a locked box:

- It has no network.
- It sees the files of its own order and nothing else, and can change none of them.
- It has no rights and cannot get any.
- It can write only into its memory, which is gone when it ends.
- Its memory, processors, processes, output and time are limited. Who does not stop is killed 30 seconds later.
- Its files come out through one narrow way, and only under the names the kind of work allows. So it can never say that it is done.

The box shares the core of the system and the driver of the graphics card with your computer. A fault in one of these two could open it. Keep your system up to date.

## What the program on the big computer may do

It runs as root, because it starts the boxes and gives each sender their own files. The service takes away most of what root may do. The program follows no link in a folder of a sender, neither when it reads nor when it writes or deletes.

The browser and the video program come from Debian. `sudo transcendental-computer renew` brings their newest repaired versions. Without it they stay as old as the installation.

It listens on no port. The only way in from outside is your SSH server.

# Transcendental Computer

## Description

Transcendental Computer lets a big computer do heavy work for small ones. A small computer such as a Raspberry Pi puts an order into its folder, and a little later a finished film or video lies there.

## Overview

The role installs one program on the host and no container that stays. The program looks into the folders of all senders, and works on as many orders at once as the computer has room for, each in locked containers of its own. It calls the same installer as the [way without Infinito.Nexus](../../README.md), so both ways give the same service.

## Features

- **Orders by SSH or cloud folder:** each sender has a folder and a key of their own, and the key opens nothing else.
- **Locked box:** the work runs without network, without rights and without a place to write that stays.
- **Side by side:** a long film and the orders of several senders work at the same time while enough cores, memory, disk and graphics card are free and the processor is cool.
- **Fair line:** the senders take turns, and a long film makes room between its pieces.
- **Steered from a hub:** one command shows the state and changes the cores, the heat limit, the hours of rest and the line, without a restart.
- **Graphics card or processor:** the same order works with an NVIDIA card and without one.
- **Kinds of work as folders:** film and video today, a new kind is one folder.

## Settings

Set these in the inventory under `applications.svc-virt-transcendental-computer.services.transcendental-computer`:

| Setting | What it does |
| --- | --- |
| `mode` | `always` lets the server work whenever memory, disk and cores are free. `polite` also waits for a cool processor and a free graphics card, for a computer somebody works on |
| `senders` | a list with `name` and `key`, the public SSH key of each small computer |

```yaml
applications:
  svc-virt-transcendental-computer:
    services:
      transcendental-computer:
        mode: always
        senders:
          - name: pi
            key: "ssh-ed25519 AAAA..."
```

A sender you take out of the list stays until you run `transcendental-computer remove NAME` on the host. The role writes the [settings file](../../docs/settings.md) once. After that a deploy sets only `mode` in it, so what you or a [hub](../../docs/steering.md) changed there stays.

## Limits

- It runs on the host itself, in no Swarm service.
- The owner of the host can read every order. More about this in [Safety](../../docs/safety.md).

## Credits

Developed and maintained by **Kevin Veen-Birkenbach**. Learn more at [veen.world](https://www.veen.world). Part of the [Infinito.Nexus Project](https://s.infinito.nexus/code), licensed under the [Infinito.Nexus Community License (Non-Commercial)](https://s.infinito.nexus/license).

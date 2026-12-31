# Kinds of work

A kind of work is one folder below [`files/kinds`](../roles/svc-virt-transcendental-computer/files/kinds/film/kind.toml). Nothing else has to change. Run `sudo ./install.sh` again and it is there, also in the `kinds.json` of every sender.

```text
kinds/film/
  kind.toml      the description
  Dockerfile     the image
  example/       an order for "transcendental-computer try film"
```

## The description

`kind.toml` is the only place for fields and limits. Every order is checked with it, and the list for the senders is made from it.

| Part | What it says |
| --- | --- |
| `about` | one sentence for the sender |
| `card` | whether it can use a graphics card |
| `results` | the names of the files that may come out, `*` stands for any signs |
| `[limits]` | memory, processors, processes, room for files in memory, size and number of the results, minutes for the whole work and for one run |
| `[fields.NAME]` | one field: `about` and `type`. With `without` it may be missing, and `without` says what happens then |
| `asks_owner` | optional. With `true` this kind has no image of its own, see [below](#a-kind-that-asks-the-owner) |
| `[pieces]` | optional. The work is done in pieces, several at the same time when the computer has room: `field` is the number that is divided, `size` the size of a piece, `results` the files of a piece |

| Type | Needs | May have |
| --- | --- | --- |
| `file` | `endings` | |
| `choice` | `choices` | |
| `whole` | `least`, `most` | `step`, `above` another field |
| `decimal` | `least`, `most` | `step`, `above` another field |
| `words` | `most` words, `bytes` in all of them | |

## The image

The box starts with the word `make`. With `[pieces]` it starts once for each piece before that, with `piece`, how many units lie before this piece, and how many it has. Pieces run in any order and beside each other, so none may need another one. `make` begins when all are there.

The limits for memory, processors and processes hold for each box. The minutes and the size of the results hold for all pieces of an order together. The minutes are made for a box with all its processors: with half of them it gets twice the time.

| It finds | What it is |
| --- | --- |
| `/order` | the order, only to read. All values are checked |
| `/pieces` | for `make` after pieces: one folder for each piece, only to read |
| `/tmp` | room for files, in memory, gone at the end |
| `CARD` | `yes` when it has the graphics card, else `no` |

It hands over its files through its output. Each part is one line with name and length, then so many bytes. The same name again adds to that file:

```text
film.mp4 1048576
...1048576 bytes...
progress 40
film.mp4 2000
...2000 bytes...
```

`progress 40` tells the sender that 40 percent are done. What it writes to its error output goes into the log, and its last line there is the sentence of `FAILED` when it ends with another code than 0.

When a run with the graphics card fails, the same work starts once more on the processor. So a kind should end with a fault when it does not reach the card.

## A kind that asks the owner

`task` runs a command that the sender wrote. So it is off until the owner says two things:

1. The image, in the [settings](settings.md): `image` under `[task]`. It must lie on the big computer already, because no box fetches one.
2. The senders, one by one: `sudo transcendental-computer allow NAME task`. `forbid NAME task` takes the permission away, and a task of this sender that works at this moment ends.

Without both a sender does not find the kind in `kinds.json`, and an order for it fails like one for a kind that does not exist. A new sender never has the permission, also not one that was removed and added again. Neither a sender nor a [hub](steering.md) can give it.

Give it only to senders whose commands you would let run in a closed box. A program that writes orders on its own and that nobody checks should not have it.

Such a kind has a folder with `kind.toml`, `run.sh` and `example/`, and exactly one field with the type `words`. It never gets the graphics card. `run.sh` runs in the box, starts the command and hands over the result. The image needs `sh`, `cp`, `rm`, `mkdir`, `wc`, `cat` and `tar`, as Debian, Alpine and most images for programming languages have them. An image with `VOLUME` is not used, because nothing would limit what a box writes there.

## The film and the graphics card

The graphics card draws every picture twice. When a part is missing in one of the two, the run fails and the processor draws these pictures. A page that draws the same number in two ways, by chance or by the clock, therefore always ends up on the processor. That is slower for a rich scene, see below.

## Measured

On a laptop with an Intel i9-12900H and a GeForce RTX 3080 Ti, one run each on 27 December 2026. Other work was running on it, so the times are a rough guide.

| Order | Graphics card | Processor |
|---|---|---|
| `film`, 600 simple pictures, 1280 x 720 | 20 seconds | 14 seconds |
| `film`, 24 pictures of a rich 3D scene, 1920 x 1080 | 12 seconds | 21 seconds |
| `film`, 500 pictures of the same scene, 1920 x 1080 | 96 seconds | not measured |
| `video`, 23 seconds cut and made smaller to 480 lines | 2 seconds | 2 seconds |

For simple pictures the processor is faster, because the graphics card draws every picture twice.

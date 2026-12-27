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
| `[pieces]` | optional. The work is done in pieces: `field` is the number that is divided, `size` the size of a piece, `results` the files of a piece |

| Type | Needs | May have |
| --- | --- | --- |
| `file` | `endings` | |
| `choice` | `choices` | |
| `whole` | `least`, `most` | `step`, `above` another field |
| `decimal` | `least`, `most` | `step`, `above` another field |

## The image

The box starts with the word `make`. With `[pieces]` it starts once for each piece before that, with `piece`, how many units lie before this piece, and how many it has.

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

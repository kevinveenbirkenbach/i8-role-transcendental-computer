# Orders

An order is a folder. Its name is its number: letters, digits, `-` and `_`, up to 80 signs.

```text
orders/my-film/
  order.json
  index.html, and every other file the work needs
  SHA256SUMS
  READY
```

- `order.json` names the kind of work and its values.
- `SHA256SUMS` names every file of the order but itself, `READY` and `CANCEL`. `sha256sum` writes it.
- `READY` is empty and comes last. Without it the order is left alone.

`order.sh` writes the last two for you.

What you may order stands in `kinds.json` in your folder: every kind, every field and every limit of this big computer.

## A film

```json
{
  "kind": "film",
  "page": "index.html",
  "first_picture": 1,
  "pictures": 48,
  "pictures_per_second": 24,
  "width": 640,
  "height": 360
}
```

- The page has a function `window.frame(n)` that gives picture `n` as a PNG data URL. `window.ready` may be a promise that ends when everything is loaded.
- The same number must always give the same picture, without chance and without a memory of the picture before. The film is made in pieces of 500 pictures, and each piece starts with a fresh page.
- The result is `film.mp4`, without sound.

A [whole example](../roles/svc-virt-transcendental-computer/files/kinds/film/example/order.json) lies in this repository.

## A video

```json
{
  "kind": "video",
  "video": "clip.mkv",
  "format": "mp4",
  "height": 720,
  "quality": "normal",
  "start": 0.5,
  "end": 12
}
```

- `format` is `mp4`, `mkv` or `mov`. `quality` is `small`, `normal` or `high`.
- `start` and `end` are seconds. Leave them out to keep the video from its beginning or to its end.
- The result is `video.mp4`, `video.mkv` or `video.mov`.

## The answer

It lies in `results` under the name of the order.

| File | What it says |
| --- | --- |
| `status.json` | `state` is `waiting`, `running`, `done`, `failed` or `cancelled`. Also the `place` in the line, the `percent` that are done, a `sentence` with the reason, when it was written and when everything is deleted |
| `report.json` | the values, how many seconds the work took, how many of them were lost to interruptions, and whether a graphics card did it. When the card failed and the processor did the work, `graphics_card_fault` says why |
| `log.txt` | what the box said, cut at a set size |
| `SHA256SUMS` | the sums of the result, the report and the log |
| `DONE` or `FAILED` | the last file. `FAILED` holds one sentence that says why |

An order that ended is never worked on again. Use a new name for a new try.

If a file is missing or a sum is wrong, the order waits, because the files may still be on their way. After 3 hours it ends as `FAILED`.

When the big computer is interrupted during the work, for example because Docker starts anew, the unfinished part begins again. Its time counts all the same. While the order waits, the `sentence` in `status.json` says how many minutes that took, and at the end `report.json` does.

An order can bring the big computer down, for example because of the graphics card. After three times without a finished piece in between, the processor does the work. When the computer goes down three times with the processor too, the order ends as `FAILED`. A changed order begins anew.

## Cancel an order

Put an empty file `CANCEL` into the order. It ends within a minute, waiting or running.

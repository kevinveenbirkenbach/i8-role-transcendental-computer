# Steering

A hub shows what the big computer does and changes how much of it is used. It does both through one command, and every answer is one JSON object. The program needs no hub: without one everything goes on with the last settings.

```bash
sudo transcendental-computer steer state
sudo transcendental-computer steer limits
sudo transcendental-computer steer set boxes.cores 8 --by Ada --signature 6a624711
sudo transcendental-computer steer order pause pi/my-film --by Ada --signature 6a624712
```

| Command | What it does |
| --- | --- |
| `state` | shows running and waiting orders and how much of the computer is in use. It writes nothing |
| `limits` | names every setting that can be changed here, with its value and its limits |
| `set NAME VALUE` | changes one setting |
| `order pause SENDER/ORDER` | the boxes of this order stand still, and no further one begins |
| `order go SENDER/ORDER` | ends the pause. The boxes of the order go on one after the other, as soon as there is room beside those that work, and before any new box |
| `order cancel SENDER/ORDER` | ends the order. The sender reads that the owner cancelled it |
| `order move SENDER/ORDER` | puts the order at the front of the line. The one moved last is the next one. Only an order whose finished pieces have to be joined still goes before it |

A change counts at the next look of the program, a few seconds later (`look_seconds`), without a restart.

## Who made a change

Behind `set` and `order` may stand `--by AUTHOR --signature NUMBER`, always both and in this order. The hub checks the signature, the command only writes both down. Without them `author` and `signature` are `null`.

`account` is the account that started the command with `sudo`, `null` when root did it itself. The hub cannot choose it, so it shows which changes came through the hub at all.

Every change is one line in `work/steering.log` below the folder of the program, on the disk before the change itself:

```text
{"at": "2026-12-30T15:21:00+00:00", "account": "hub", "author": "Ada", "signature": "6a624711", "setting": "boxes.cores", "before": 16, "after": 8}
```

## The state

```json
{
  "ok": true,
  "seconds_old": 2.4,
  "written_at": "2026-12-30T15:21:07.412+00:00",
  "mode": "polite",
  "pause": false,
  "stands_still_because": null,
  "no_box_begins_because": "only 2.5 cores are free",
  "computer": {
    "cores": 20,
    "cores_in_use": 17.5,
    "cores_for_boxes": 12,
    "memory_percent_in_use": 48,
    "swap_percent_in_use": 3,
    "disk_gigabytes_free": 212,
    "degrees": 84,
    "graphics_card": {
      "percent_in_use": 71,
      "megabytes_free": 9120
    }
  },
  "running": [
    {
      "sender": "pi",
      "order": "my-film",
      "kind": "film",
      "state": "running",
      "percent": 37,
      "expected_end": "2026-12-30T15:48:30.000+00:00",
      "boxes": 3,
      "cores": 12,
      "graphics_card": true,
      "sentence": ""
    }
  ],
  "waiting": [
    {
      "sender": "walle",
      "order": "clip-7",
      "kind": "video",
      "state": "waiting",
      "place": 1,
      "expected_end": null,
      "sentence": "orders before this one: 1"
    }
  ]
}
```

| Field | What it says |
| --- | --- |
| `written_at`, `seconds_old` | when the program looked last. It looks every `look_seconds`; when the answer is much older, the program does not run or copies something large |
| `stands_still_because` | why every box stands still at this moment: a pause for all work, or a processor that is too hot |
| `no_box_begins_because` | why no further box began at the last try, `null` when nothing waits for one |
| `cores_in_use` | by everything on this computer, not only by the boxes. `null` right after the start |
| `cores_for_boxes` | how many cores the boxes may use together |
| `degrees` | `null` without a sensor |
| `graphics_card` below `computer` | `null` without a card, and while no box works, so that the card can sleep |
| `kind` | `null` as long as the order does not name one that is known |
| `state` of an order | `running`, `waiting` or `paused` |
| `sentence` | why an order waits, or why the boxes of a running one stand still. Empty while they work |
| `expected_end` | from the speed so far. `null` as long as too little is done, during a pause, and for every order that waits |

## The limits

Each setting has a smallest and a largest value, or a list of choices. `set` takes exactly these. This is a part of the answer:

```json
{
  "ok": true,
  "limits": {
    "rest.pause": {
      "value": "no",
      "choices": ["no", "yes"],
      "unit": "",
      "about": "yes lets every box stand still and begins none until it is no again"
    },
    "boxes.cores": {
      "value": 16,
      "least": 1,
      "most": 16,
      "unit": "cores",
      "about": "How many cores all boxes get together"
    },
    "stop_degrees": {
      "value": 97,
      "least": 86,
      "most": 97,
      "unit": "degrees Celsius",
      "about": "Above this heat of the processor every box stands still, in both modes"
    }
  }
}
```

`value` is `null` when the line is missing in the file: then this is not looked at. The limits can move. The heat at which the work goes on always stays below the one at which it stops, and the number of cores is that of the computer.

An answer to `set`:

```json
{
  "ok": true,
  "setting": "boxes.cores",
  "sentence": "boxes.cores is 8 now"
}
```

## When something is refused

The answer has `ok` and one sentence, and nothing was changed:

```json
{
  "ok": false,
  "sentence": "boxes.cores must be a whole number from 1 to 16 (cores)"
}
```

| Exit code | What it means |
| --- | --- |
| 0 | done |
| 1 | refused, the sentence says why |
| 2 | the command does not know these words |

## What it cannot do

- It starts no program, adds no sender and gives nobody a permission.
- It changes no setting that is missing in `limits`: not the folder, not the limits of a sender, not the image of a task.
- It never sets the heat at which everything stops above 97 degrees, the value that comes with the program. It can only lower it.
- It opens no port. Who may start it as root may steer.

The settings file stays the only place for settings. The command changes one line in it and leaves all others alone, comments included. What you change there by hand shows in `limits`, and the other way round. When the file is damaged, the program goes on with the last good settings, and the command refuses every change until the file is right again.

## Let a hub use it

The hub needs an account on the big computer that may start this command and nothing else as root. For an account `hub` this is one line in `/etc/sudoers.d/transcendental-computer`:

```text
hub ALL=(root) NOPASSWD: /usr/local/bin/transcendental-computer steer *
```

Whatever stands behind `steer` is read by this command alone, and it refuses every word it does not know. The command never goes through a shell of its own. The hub should start it with a list of words, not with a line of text.

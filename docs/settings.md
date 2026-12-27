# Settings

All settings stand in `/etc/transcendental-computer/settings.toml`. After a change, restart the program. An order that is running goes on after its last finished piece.

```bash
sudo systemctl restart transcendental-computer
```

| Setting | What it does |
| --- | --- |
| `folder` | where orders, results and unfinished work lie. It must be new or empty, so that files of yours are never mixed in or deleted |
| `mode` | `polite` for a laptop: the work waits while you need the computer. `always` for a server: only memory and disk count |
| `look_seconds` | how often it looks for new orders and for `CANCEL` |
| `grace_seconds` | how long a box has to stop by itself |
| `fault_minutes` | how long an order rests after a fault of the big computer |
| `incomplete_minutes` | how long it waits for missing files of an order |
| `keep_days` | after how many days orders and results are deleted |
| `log_kilobytes` | where the log is cut |
| `stop_degrees`, `go_on_degrees` | at the first temperature every box stands still, at the second it goes on. This counts in both modes |
| `[order]` | how many files and gigabytes one order may have |
| `[sender]` | how many orders, files and gigabytes one sender may have lying there, finished ones included, and how many connections at once |
| `[polite]`, `[always]` | what must be free before work begins in this mode |

In `[polite]` and `[always]`:

| Setting | The work waits when |
| --- | --- |
| `memory_percent` | less of the memory is free |
| `disk_gigabytes` | less of the disk is free |
| `degrees` | the processor is hotter |
| `card_percent` | the graphics card is busier |
| `card_megabytes` | less memory of the graphics card is free |

Leave a line out, and this is not looked at. The limits of each kind of work stand in its [description](kinds.md).

## When a sender is full

- Too many orders: the newest wait outside the line, and `notice.json` in the folder of the sender names them.
- Too many files or gigabytes of orders: the key can only fetch, until old orders are deleted on their day.
- The results of a sender may take as many gigabytes as the orders. Above that, the next orders of this sender wait.

Orders without `READY` are never deleted, because somebody may still be working on them. They count against the limits of their sender. `sudo transcendental-computer status` shows where they lie. Delete the folder by hand when nobody needs it.

## How much disk it needs

A sender can fill the gigabytes of `[sender]` with orders and about once more with results. The program also keeps a copy of each order that is not done yet. With less than `disk_gigabytes` free, all senders wait. When that lasts longer than `fault_minutes`, another order could begin and the copies and pieces of unfinished work would free enough, the order that takes most of them fails, so that the others can go on. This also happens when your own files filled the disk. An order that waits alone stays until there is room.

The program never deletes files that a sender put there before their day comes. When those alone fill the disk, all senders wait until somebody deletes orders or makes room, and the status of each order says so. To be safe, keep free for each sender three times the gigabytes of `[sender]` plus the largest `output_gigabytes` of a kind of work, and `disk_gigabytes` once. This holds for senders with SSH. Nothing here limits a folder in a cloud: limit it in the cloud, or let it lie on another disk. For many senders take a larger disk, or lower `gigabytes` in `[sender]`.

# 001 - A big computer works for small ones

A small computer such as a Raspberry Pi is cheap to run and slow. A big computer with a graphics card is fast and often idle. The Transcendental Computer joins them: the small one puts an order into a folder, the big one works on it in a locked box and puts the result back.

It grows out of the film station of [walle](https://github.com/kevinveenbirkenbach/walle/tree/main/scripts/host/films), which makes films for one sender and is MIT licensed.

## User Story

As the owner of small computers, I want them to hand heavy work to my big computer, so that a film or a video is ready in minutes instead of a night.

As the owner of the big computer, I want to install this with a few commands or as a role of Infinito.Nexus, so that I can set up computing power quickly.

As the owner of the big computer, I also want that no order can read my files, reach the internet or block the computer.

## Decisions (operator-confirmed 2026-12-26; do not re-litigate)

1. **Name**: Transcendental Computer. Repository `i8-role-transcendental-computer`, public, on the account `kevinveenbirkenbach`.
2. **Two ways to install**: as a role of Infinito.Nexus and alone, without Infinito.Nexus.
3. **Way of an order**: a folder. Files come into it by Nextcloud or by SSH with a key. Rejected: Nextcloud only, because not everybody has one; a web address with a login, because it is a new open door somebody has to guard; waiting for Dosentelefon, because it does not exist yet. Dosentelefon may bring orders later.
4. **What an order may start**: only fixed kinds of work, set by the owner of the big computer. Rejected: programs or images a sender brings.
5. **First version**: films from drawn pages, and converting and cutting videos. Everything else is [requirement 002](002-more-kinds-of-work.md).

## Decisions of the agent (proposal, open until the operator confirms them)

| # | Question | Proposal | Why |
| --- | --- | --- | --- |
| 1 | How are both ways of installing kept the same? | One program and one installer. The role calls the same installer | Two installers would drift apart |
| 2 | Who sees what? | Each sender has a folder of its own, and an SSH key of its own that opens only this folder | One lost key opens one folder |
| 3 | Who is next? | One order at a time, the senders in turn, the oldest order of each first. A long film makes room after each piece when another sender waits, and goes on later | One busy sender or one long film cannot keep the others out |
| 4 | How is the graphics card used? | A kind says whether it can use one. Without a card the same kind runs on the processor, slower | It also has to work on a server without a card |
| 5 | Laptop or server? | One setting. `polite` waits while memory, disk, heat or graphics card are short, as the film station does. `always` checks only memory and disk. Both stop at a hard limit for the temperature | The owner of a laptop goes first, a server is there to work, and no computer may overheat |
| 6 | Name of the role | `svc-virt-transcendental-computer` | Core does not select a role that stands directly below `svc` |
| 7 | Licence | Infinito.Nexus Community License, with the MIT notice of the parts taken from walle | As the other roles for walle |
| 8 | What comes first? | The way without Infinito.Nexus, then the role | The released core 17.0.0 cannot verify external roles yet |

## Approach

```mermaid
flowchart TD
    subgraph P["🧭 0 · Preparation"]
        P1["📋 This requirement"] --> P2{"✅ Operator approves?"}
        P2 -- "✏️ corrections" --> P1
    end
    P2 -- "🤖 yes" --> A1
    subgraph A["🛠️ A · Without Infinito.Nexus"]
        A1["🧩 Folder, line, locked box, two kinds"] --> A2{"🧪 Tests green?"}
        A2 -- "🔴 no: fix" --> A1
    end
    A2 -- "🟢 yes" --> B1
    subgraph B["📦 B · Role of Infinito.Nexus"]
        B1["🧩 Role calls the same installer"] --> B2{"🧪 Role audit and tests green?"}
        B2 -- "🔴 no: fix" --> B1
    end
    B2 -- "🟢 yes" --> C1
    subgraph C["💻 C · Real computers"]
        C1["🎬 walle's film on the laptop"] --> C2{"💬 Operator feedback?"}
        C2 -- "✏️ changes" --> A1
    end
    C2 -- "👍 fits" --> D1["🏁 walle moves over, his film station goes"]
```

How one order runs:

```mermaid
flowchart TD
    S["📥 Sender puts files, order.json and SHA256SUMS into orders/NAME, READY as the last file"] --> L{"💤 Is the computer free and the sender next?"}
    L -- "no" --> W["⏳ status.json: waiting, place in the line"]
    W --> L
    L -- "yes" --> C{"🔎 Copy it. Sums, kind and values right?"}
    C -- "values wrong" --> F["❌ results/NAME: one sentence, log, FAILED"]
    C -- "files not complete" --> W
    C -- "yes" --> R["📦 Locked box works, status.json: running"]
    R -- "failed, hung or cancelled" --> F
    R -- "done" --> G["✅ results/NAME: files, report, log, SHA256SUMS, DONE as the last file"]
```

## Acceptance Criteria

### Order and result

- [ ] An order without `READY` is left alone. An order that has a `DONE` or `FAILED` is never worked on again.
- [ ] A wrong sum, a missing or an additional file lets the order wait. After a set time it ends as `FAILED` with one sentence.
- [ ] An unknown kind, an unknown field or a value outside its limits ends as `FAILED` with one sentence before a box starts.
- [ ] `status.json` of each order says waiting with its place in the line and the reason, running with its progress, done, failed or cancelled, and when it was last written.
- [ ] The name of the folder is the number of the order. The same order sent twice is worked on once, and its result stays.
- [ ] The log of the box lies beside every result, also when the order failed. It is cut at a set size.
- [ ] A file `CANCEL` in the order ends it, waiting or running, within one minute.
- [ ] `DONE` appears only after all files and sums of the result are written.
- [ ] Orders and results are deleted after a set number of days, and `status.json` names that day beforehand.
- [ ] Each sender finds a file that lists the kinds, their fields and their limits. It is made from the same source the checks read.
- [ ] A fault of the big computer, such as a full disk or a missing image, leaves the order waiting and is never written down as a fault of the order.

### Several senders

- [ ] With ten waiting orders of one sender, an order of a second sender is worked on second.
- [ ] An order that fails, hangs or is not complete yet never keeps the next one from its result.
- [ ] While a long film runs, a short order of another sender starts after the current piece. The film goes on afterwards and loses no finished piece.
- [ ] Size and number of the orders of one sender are limited.
- [ ] A sender can neither list nor read the folder of another one.

### Safety

- [ ] The box finds no network, no file of the big computer besides its own order, no rights to gain and no place to write that stays.
- [ ] Memory, processors, number of processes, size of the output and time are limited for each kind.
- [ ] An order that ignores the stop signal is killed after its time plus 30 seconds, and no container is left.
- [ ] A link, a device or a name with `..` that a sender puts into any of its folders never makes the program read or write outside of them.
- [ ] Only the program writes `DONE` and `FAILED`. The box cannot create them.
- [ ] The key of a sender opens no shell, no forwarding and no other folder.
- [ ] The guide says plainly that the owner of the big computer can read every order.

### Kinds of work

- [ ] **Film**: a page is drawn picture by picture and becomes a film with exactly the ordered number of pictures. An interrupted film goes on after its last piece.
- [ ] **Video**: an order names format, size, quality, start and end from fixed lists and limits. It cannot pass options of its own to the video program.
- [ ] Both kinds give a result with a graphics card and without one. The report says which was used and how long it took.
- [ ] A new kind is one folder with a description and an image. No other file changes.

### Installation

- [ ] On a fresh Debian, Ubuntu and Arch with Docker, a clone and two commands lead to the first finished order.
- [ ] A missing Docker, or a missing NVIDIA Container Toolkit on a computer with an NVIDIA card, is named with the way to install it.
- [ ] One command adds a sender and prints what has to be done on the small computer, and one removes it.
- [ ] `status` shows the line, the running order and the last results. `uninstall` removes everything except orders and results, and says where they are.
- [ ] A second run of the installer changes nothing.
- [ ] The role gives the same service. `python -m cli.contributing.role.audit` of core has no finding.
- [ ] A small script for the sender puts an order in, waits with a time limit and fetches the result. It needs only a shell, rsync and SSH.
- [ ] A transfer that breaks off goes on where it stopped, in both directions.
- [ ] The small computer may switch off or lose its connection at any time. The order goes on, the end of the waiting time cancels nothing, and the script fetches the result later.
- [ ] The script calls a result done only after it has checked `SHA256SUMS`, because Nextcloud can bring `DONE` before the files.

### Tests

- [ ] **Unit**: line, checks, limits, status, cancelling, deletion, links, heat limit.
- [ ] **Integration**: a real box for a good order, a failing, a hanging and a cancelled one, and one that tries to write `DONE`.
- [ ] **E2E**: two senders with two keys against one server, one of them cut off during the upload and during the work, all in containers and without a graphics card. The graphics card and the laptop are tested by hand and written down with date and time taken.

## Not in this version

Several big computers, waking a sleeping computer, rented computers, orders over Dosentelefon.

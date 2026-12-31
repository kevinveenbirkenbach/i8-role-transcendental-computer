# 004 - Several computers as one

Follows [requirement 003](003-steering-and-agents.md). There one big computer works for others. This requirement joins several of them: the owner says which computer does which work, who steps in, and what each computer offers at all.

## User Story

As the owner of several computers, I want to set for each kind of work which computer does it and which one is the substitute, so that work goes on when a laptop is off.

As the owner of a computer, I want to release each program and each resource myself and see on my desktop what is running, so that nobody uses more of it than I allow.

## Decisions (operator-confirmed 2026-12-30; do not re-litigate)

1. **A fixed list, known to all**: for each kind of work the computers stand in an order, first the main one, then the substitutes. No computer is the head of the others (decision fc323569555ed7c3).
2. **Everything is closed until it is released**: per computer, program and sender. A program runs in a box. It runs directly on the computer only after a release of its own (decision a887e96978db6e1a).
3. **A widget for GNOME** shows what is running and lets the owner release directly (same decision).
4. **Own commands of agents** are allowed in the closed box of requirement 003, but not for the uncensored helper of walle (decision 6a624711bf76fdfe).
5. **It is a role of Infinito.Nexus**: configured and installed as one. The role `svc-virt-transcendental-computer` of this repository already is.

## Decisions of the agent (proposal, open until the operator confirms them)

| # | Question | Proposal | Why |
| --- | --- | --- | --- |
| 1 | Where does the list live? | In the inventory. The role writes the same list to each computer and each sender | One place to change it, and no computer has to ask another one |
| 2 | Who picks the computer? | The sender goes through the list and takes the first one that says yes | Works without a head, also when half of them are off |
| 3 | How does nobody work twice? | An order has one number. The sender withdraws it from the first computer before it goes to the substitute. A computer that was cut off does not start an order whose time has run out | Double work costs hours, and two results confuse |
| 4 | When does the substitute step in? | When the first one is off, refuses, or gives no sign of life for a set time | A busy laptop is no broken laptop |
| 5 | May a release in the widget go beyond the inventory? | Yes, on this computer alone, until a set time or for good. The widget shows the difference | The person at the computer has the last word about it |
| 6 | How does the widget talk to the station? | Through the same command as the hub. It gets no rights of its own | One interface, one set of rules |
| 7 | Can everything run directly? | Only programs that are installed on the computer already and stand in the list by name. Never a command of an agent | Directly means that it can read the files of the owner |

## How it could look in the inventory

```yaml
work:
  film:
    computers: [laptop-1, laptop-2]
    substitute_after_minutes: 10
  language-model:
    computers: [laptop-1]
releases:
  laptop-1:
    film: {runs_in: box, senders: [walle], boxes: 4}
    language-model: {runs_in: box, senders: [walle, beyond], when: no-film}
  laptop-2:
    film: {runs_in: box, senders: [walle], boxes: 2}
```

## Approach

```mermaid
flowchart LR
    I["Inventory: list and releases"] --> R["Role"]
    R --> S["Sender"]
    R --> A["Computer 1"]
    R --> B["Computer 2"]
    S -->|"first"| A
    S -.->|"off or refused"| B
    W["Widget in GNOME"] --> A
    H["Hub"] --> A
    H --> B
```

## Acceptance Criteria

### Joining

- [ ] A second computer joins with one entry in the inventory and one run of the role.
- [ ] With the first computer off, the substitute takes the order after the set time, and the result comes back the same way.
- [ ] The first computer returns and does not start the order again. Exactly one result arrives.
- [ ] With all computers off the order waits, and the sender says so.
- [ ] Two computers with different lists notice it and say which one is older.

### Releases

- [ ] A program, a sender or a resource that is not in the list is refused with one sentence, before a box starts.
- [ ] A program runs directly only when the owner released this one by name with a confirmation of its own. A command of an agent never does.
- [ ] The uncensored helper reaches the language model and nothing else.
- [ ] Taking a release back ends the running work of this sender at once or after the piece, as the owner chooses.

### Widget

- [ ] It shows what runs, for whom, and how much of processor, memory and graphics card it takes.
- [ ] With one click the owner pauses everything on this computer. A new release asks for a confirmation.
- [ ] Without the station it says so and does not slow the desktop.

### Tests

- [ ] **Unit**: order of the computers, releases, end of an order's time.
- [ ] **Integration**: two stations, one of them cut off in the middle of an order.
- [ ] **E2E**: the role installs two computers and one sender in containers, the first one is stopped, one result arrives.

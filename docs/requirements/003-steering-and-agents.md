# 003 - Steered from the hub, open to agents

Follows [requirement 001](001-orders-from-small-computers.md). Its first version works on one order at a time with fixed limits in a file. This requirement uses the whole computer, lets the owner steer it from the hub, and gives agents a place for their heavy work.

## User Story

As the owner of the big computer, I want to see all calculations in the hub and set there how many cores they get, so that they are fast when I am away and leave me room when I work.

As an agent on another computer, I want to hand heavy work to the Transcendental Computer over [Dosentelefon](https://github.com/kevinveenbirkenbach/dosentelefon), so that I need no login on it and no open door into its network.

## Decisions (operator-confirmed 2026-12-30; do not re-litigate)

1. **Use the free processors**: work runs side by side as far as the computer allows it at that moment, not one piece after the other.
2. **The hub steers it**: the Transcendental Computer, its calculations and the cores they get can be controlled from the hub.
3. **Agents use it**: as soon as it is ready, it is the place for remote computing of the agents, together with Dosentelefon.
4. **Own commands of agents**: allowed in the closed box of the kind `task`, but not for the uncensored helper of walle (decision 6a624711bf76fdfe).

## Decisions of the agent (proposal, open until the operator confirms them)

| # | Question | Proposal | Why |
| --- | --- | --- | --- |
| 1 | How many pieces at once? | Look again before each piece. Start one more while cores, memory, graphics card and temperature allow it, up to a set number | A fixed number is too much on a busy day and too little at night |
| 2 | Who holds the settings? | The Transcendental Computer. The hub reads and changes them through a command that answers in JSON. It stores no setting and shows the last state with its age | Two places would drift apart, and it must also work without the hub. The hub runs in a container and can only start fixed commands on the computer |
| 3 | What does the interface allow? | `state`, `limits`, `set NAME VALUE` and `order pause`, `go`, `cancel` or `move`. It never starts a program and never adds a sender. The owner signs each change in the hub | A fault in the hub must not open the computer |
| 4 | Can the heat limit be switched off? | No. It can be set up to the hard stop of requirement 001 | No computer may overheat |
| 5 | How does an order come over Dosentelefon? | As a parcel. A small carrier program checks sender and signature and puts it into the folder of that sender, as SSH and Nextcloud do. The result goes back the same way | The rules for orders stay in one place |
| 6 | Files over 64 MiB, the limit of a parcel? | Split into numbered parcels. The letter carries the list of sums, a very long list comes as a parcel of its own. Work starts when all are there | Films and repositories are often larger |
| 7 | What may an agent run? | A new kind `task`: a folder and one command, in an image the owner has set. No internet, no login, nothing of the big computer, fixed limits for time, memory and cores | Tests and builds need a command of their own. This widens decision 4 of requirement 001, confirmed above as decision 4 |
| 8 | The computer has a queue of its own for other heavy work? | Measure the free cores and the free memory before each piece, and name in `state` what is taken | The same cores must not be given away twice |
| 9 | Who goes first? | The owner, then the order the hub shows. Without a choice the senders take turns | As in requirement 001 |

## Approach

```mermaid
flowchart LR
    A["🤖 Agent anywhere"] -- "sealed parcel" --> D["🥫 Dosentelefon"]
    P["🍓 Small computer"] -- "SSH or Nextcloud" --> F
    D --> F["📥 Folder of the sender"]
    F --> T["💻 Transcendental Computer<br>as many boxes as fit"]
    H["🎛️ Hub<br>cores, heat, order, pause"] <-- "command with JSON" --> T
    T --> R["🎁 Result, back the same way"]
```

```mermaid
flowchart TD
    A["🧩 1 · Several pieces at once"] --> B["🎛️ 2 · Interface and view in the hub"]
    B --> C["🥫 3 · Orders over Dosentelefon"]
    C --> E["🤖 4 · Work of agents"]
```

## Acceptance Criteria

### Several pieces at once

- [ ] On a free computer a long film runs in several boxes at once. The result is the same film as with one box. *Shown with stand-ins in `test_side_by_side.py`; still open with a real long film.*
- [x] A further box starts only while enough cores, memory, disk and graphics card are free and the processor is below the limit. *`TestBeside` in `machine/test_computer.py`; what other orders may still take counts as taken, shown by `orders/test_queue.py`*
- [ ] When the owner starts work of their own, no further box starts, and the running ones step back behind it. *The first half is shown by `TestBeside`; the second is still open, it needs a measurement on the big computer.*
- [x] A piece that fails loses no finished piece. After a restart no box is left and no piece is made twice. *`test_a_fault_of_the_computer_lets_the_other_pieces_of_the_order_end` and `test_a_stop_ends_all_boxes_and_after_the_start_no_piece_is_made_twice` in `test_side_by_side.py`*
- [ ] Time and temperature with one box and with several are measured on a real order and written into the guide.

### Steering from the hub

- [ ] The hub shows each running and waiting order with sender, kind, progress and expected end, and the cores, memory, graphics card and temperature in use. *The command `state` gives all of it, shown by `TestState` in `steering/test_steered.py`; the view in the hub is open.*
- [ ] These can be changed in the hub and count without a restart: cores for all work, cores for one order, boxes at once, heat limit, mode for laptop or server, times of rest, order of the line, pause. *The command does it, shown by `steering/test_steered.py` and `test_changed_settings_count_at_the_next_look`; the controls in the hub are open.*
- [x] Each change is refused outside its limits with one sentence, and is written down with time, author and the number of the signature. *`TestSet` and `TestLog` in `steering/test_command.py`*
- [x] `state` answers in less than one second, writes nothing and names its time. `limits` gives the smallest and the largest value of each setting, so that the hub draws its controls from it. *`test_it_answers_within_a_second_and_writes_nothing` and `test_each_setting_takes_what_its_limits_say_and_nothing_else` in `steering/test_command.py`*
- [ ] A change in the settings file shows in the hub, and the other way round. *`limits` reads the file each time and `set` changes one line in it, shown by `TestSet`; the view in the hub is open.*
- [x] Without the hub everything goes on with the last settings. *No test starts a hub; `test_damaged_settings_and_another_folder_change_nothing` in `machine/test_computer.py` shows that the last good settings stay.*
- [ ] The interface opens no port. A user without the right can change nothing. *The first half is shown by `test_the_command_opens_no_port`; the second is checked by `system.sh` of the installation tests, which has not run yet.*

### Agents over Dosentelefon

- [ ] An agent with a valid role gets the result of its order without any other login on the big computer.
- [ ] An unknown role, an expired one or one without the right for this kind is refused before a box starts. *A sender without the permission is refused before a box starts, shown by `TestPermission` in `test_task.py`; roles of Dosentelefon are open.*
- [ ] An order over several parcels begins only when all are there and all sums fit. The same order twice is worked on once.
- [ ] The result is sealed for the sender alone. The carrier sees neither order nor result.
- [ ] After the end date of a role nothing of it is accepted, and its orders and results are deleted on their day.
- [ ] A `task` finds no internet, no login and no file besides its own folder, proven by the same tests as the other kinds. *Written in the integration test `test_task.py`, which has not run yet. The unit test `test_task.py` shows that the box is locked by the same words as for the other kinds.*

### Tests

- [ ] **Unit**: when a further piece starts, limits of each setting, rights of the interface, joining of parcels.
- [ ] **Integration**: two boxes side by side, one of them failing; a change of cores while an order runs.
- [ ] **E2E**: an agent in a container orders over Dosentelefon, the hub limits the cores meanwhile, and the result comes back.

## Already there

The film station of walle draws up to four pieces at once, in work since 30 December 2026. Its measurements and its rule for a further piece are the start for step 1.

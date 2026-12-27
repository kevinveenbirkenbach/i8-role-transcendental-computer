# 002 - More kinds of work

Follows [requirement 001](001-orders-from-small-computers.md) and starts after its first version runs.

## User Story

As the owner of small computers, I want to hand over more than films and videos, so that one big computer serves all my heavy work.

## Decisions (operator-confirmed 2026-12-26; do not re-litigate)

1. **3D scenes**: a finished Blender scene becomes pictures or a film.
2. **Speech to text**: a recording becomes a text with times, for subtitles.
3. **Language models**: a text goes in and an answer comes out, on the own graphics card.

## Decisions of the agent (proposal, open until the operator confirms them)

| # | Question | Proposal | Why |
| --- | --- | --- | --- |
| 1 | A fourth kind? | Text to speech, for narration | walle asked for it: 178 seconds of speech took his Raspberry Pi more than seven minutes |
| 2 | Where do the models come from? | The owner loads them once by a command. The box stays without internet | An order must not start a download |
| 3 | Does the language model stay loaded? | No. It handles a list of texts in one order. For a chat there is the role `svc-ai-ollama` of Infinito.Nexus | A service that always runs would hold the memory of the graphics card |
| 4 | Scripts inside a Blender scene? | Switched off | A scene from outside may carry a program |

## Approach

```mermaid
flowchart TD
    A["🏁 Requirement 001 runs"] --> B["🧩 One kind, one folder, one pull request"]
    B --> C{"🧪 Tests of this kind green, with and without a card?"}
    C -- "🔴 no: fix" --> B
    C -- "🟢 yes" --> D{"💬 Operator feedback?"}
    D -- "✏️ changes" --> B
    D -- "👍 fits, next kind" --> B
```

## Acceptance Criteria

### Each kind

- [ ] It is one folder with a description and an image, and changes no other program file.
- [ ] The rules for safety in requirement 001 hold for it, proven by the same tests.
- [ ] Its report names the model or program with its version and the time taken.
- [ ] The licence of each model and program is named in the guide.

### 3D scenes

- [ ] A scene gives exactly the ordered pictures. A script inside the scene does not run.

### Speech to text

- [ ] A recording gives a text and a subtitle file with times. The recording is deleted together with its order.

### Language models

- [ ] A list of texts gives one answer for each, in the same order. A model that was not loaded by the owner is refused with one sentence.

### Text to speech

- [ ] A text gives a sound file with one of the fixed voices. No voice of a real person can be copied with it.

### Tests

- [ ] **Unit**: fields and limits of each kind.
- [ ] **Integration**: the smallest useful order of each kind in the locked box, on the processor.
- [ ] **E2E**: one order of each kind from a sender to its result.

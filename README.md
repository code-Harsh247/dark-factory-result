# Dark Factory

A team of four AI agent seats in a BAND room, plus one gate script, that takes one dispatched task per stage and builds, tests and accepts a working service with no further human input.

- **Team:** BitsAndBytes: Harsh (`code-Harsh247`) and Aman (`amanjuneja420`)
- **Track:** exposure
- **Result:** all four stages accepted by the gate in one judged run (Dec 19 to 21, 2026): stage 1 at `380a867`, stage 2 at `61932e9`, stage 3 at `e31d423`, stage 4 at `8fa9b81`. The official isolated check (`harness run --mode isolated`, on a clean clone, a portion of the full tests) passes all four, highest contiguous stage 4.
- **Mandates used:** tag `mandates-v3` of our factory repository, the files in `mandates/` here.

This repository is the run's result repository. It still has the history the factory wrote, including the gate's merge commits and the acceptance records.

## How to read this repository

| Path | What it is |
| --- | --- |
| [FACTORY.md](FACTORY.md) | The factory: seats, setup, design choices, failures, costs and time, how bad work is caught. Start here. |
| [mandates/](mandates/) | One file per seat. Each starts with its harness, model and effort. |
| `room.json` | The BAND room of the judged run, as downloaded, not edited. |
| `usage.json` | Tokens per model, from `python -m harness usage`. |
| `stage-N/` | The service the factory built for stage N. Each has a `Dockerfile` and a `RUN.md`. Stage N is stage N-1 carried forward and extended. |
| `protocol/handoff-card.md` | The card formats the seats use. |
| `gate/gate.py` | The acceptance script. |
| `factory/stage-N/` | Everything the seats wrote for stage N: ledger, cards, verdicts, reports, `ACCEPTED.md`, the Builder's `attempts.md`. |
| `acceptance/stage-N/` | The Verifier's black-box checks for stage N. |

## The seats

| Seat | Harness, model, effort | Job |
| --- | --- | --- |
| Coordinator | Claude Code, `claude-sonnet-5-5`, medium | Keeps the numbered requirement ledger and the stage state, runs the gate. Writes no code, judges nothing. |
| Builder | Claude Code, `claude-opus-5-5`, high | Implements on its own branch. |
| Verifier | Codex, `gpt-6.2-sol`, low | Writes black-box checks from the task before the code exists. Never reads the source. |
| Falsifier | Codex, `gpt-6.2-sol`, medium | Tries to show the checks would still pass on wrong code. |

The gate accepts a commit only when the Verifier's PASS and the Falsifier's APPROVED name the same commit and the same checks commit.

## Running a stage's service

Follow `stage-N/RUN.md`. It builds from that folder's `Dockerfile`.

## Human input during the judged run

Each stage was started by one dispatch message from a person, mentioning only the Coordinator. A usage limit stopped the run three times, and each time a person posted one plain message to resume it. Times are IST, and `room.json` has them as written:

- **Stage 2, Dec 20 06:55** (Claude usage limit), to the Coordinator and the Builder.
- **Stage 3, Dec 20 12:31** (ChatGPT usage limit), to the Falsifier and the Coordinator.
- **Stage 4, Dec 21 11:18** (Claude usage limit), to the Builder and the Coordinator.

The message was the same each time: "Continue. Your last turn ended on a usage limit that has now reset; resume from your last card and the files in factory/stage-N/." We gave no hints about the work. These are the only human messages in the room besides the four dispatches (7 in total). Whether the organisers count such a resume as ops recovery is not confirmed by us.

The room in `room.json` is the second judged attempt. The first was stopped by us about five minutes in, before any build, to redo the seat setup; nothing from it is in this repository.

## Written with AI help

Both of us used AI coding assistants to write the factory tooling and to draft these documents. The product in `stage-*/` was written only by the factory's seats.

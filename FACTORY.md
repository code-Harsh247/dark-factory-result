# Dark Factory: factory design

A dark factory is a team of AI agents that takes one dispatched task per stage and builds, tests and accepts a working service with no further human input. Ours has four agent seats in a BAND room and one script gate. State lives in files in the result repository, not in chat. This file says how to stand it up, why it is built this way, what it cost, what went wrong and how it catches bad work. Anything we did not see ourselves is marked **unverified**.

Judged run in one line: all four stages of the exposure track accepted by the gate in one room, Dec 19 to 21, 2026, with 4 dispatch messages and 3 plain "continue" messages after usage limits (see [The judged run](#the-judged-run)).

## Seats

| Seat | Harness and model | Effort | Mandate | May touch |
| --- | --- | --- | --- | --- |
| Coordinator | Claude Code, `claude-sonnet-5-5` | medium | [mandates/coordinator.md](mandates/coordinator.md) | Cards, `LEDGER.md`, `STATE.md`. Runs the gate. Never writes code, never judges correctness. |
| Builder | Claude Code, `claude-opus-5-5` | high | [mandates/builder.md](mandates/builder.md) | `stage-N/` on branch `stage-N/build`, in its own worktree. Never `acceptance/`. |
| Verifier (blind) | Codex, `gpt-6.2-sol` | low | [mandates/verifier.md](mandates/verifier.md) | `acceptance/stage-N/` on branch `stage-N/verify`. Never reads the implementation. |
| Falsifier | Codex, `gpt-6.2-sol` | medium | [mandates/falsifier.md](mandates/falsifier.md) | Reads everything, edits nothing on a stage branch; works in a scratch worktree. |
| Gate (a script, not an agent) | Python standard library | n/a | [gate/gate.py](gate/gate.py) | Accepts and merges; writes the acceptance record. |

Fallback models were prepared for stalls (`claude-haiku-5-5` and `claude-sonnet-5-5` on the Claude seats, `gpt-6-luna` on the Codex seats, **unverified** on a seat). They were not used: the watchdog that would switch them posts as the human, so we kept it off in the judged run. Each mandate is generic: no product vocabulary, endpoints or field names of any task. Product detail arrives only in the dispatched task.

## Why four seats and a gate

- The **Builder** writes the code and never decides whether it passes.
- The **blind Verifier** writes black-box acceptance checks from the task before any code exists and never reads the source, so its checks cannot be shaped by the implementation.
- The **Falsifier** attacks the checks, not the code: it tries to show the checks would still pass if the code were wrong (diff of tests against earlier versions, revert the implementation, empty the changed functions, mutation testing, each reported with a reproduction command). A surviving mutant that matters is a rejection.
- The **Coordinator** turns the task into a numbered ledger, sequences the stage and runs the gate. It writes no code and judges nothing.
- The **gate** accepts a commit only when the Verifier's PASS and the Falsifier's APPROVED name the same full commit hash and the same checks commit, the commit is the head of the stage branch, only `stage-N/` changed, checks changed only `acceptance/stage-N/`, the tree is clean, and it merges without squashing. Any new commit voids every earlier verdict.
- Builder and checkers differ in harness and model on purpose: Claude builds, GPT through Codex checks. A blind spot of one model is less likely to be shared by the seats that judge its work.

Evidence that the split matters: in all four judged stages the Verifier passed the Builder's first build and the Falsifier then rejected it (see [Bad work caught](#bad-work-caught-in-the-judged-run)). A single reviewer who wrote the checks and also judged them would have accepted those builds.

We have no evidence for a fifth seat. We would add one only if a run showed work no existing seat could do.

## How a stage runs

1. A person posts one dispatch message: the task (or the file holding it), the result repository, the base commit, the deliverable folder, and the official checking command. Nothing else is human input.
2. The Coordinator saves the task unchanged, writes `LEDGER.md` (one line per requirement, each quoting the task words it comes from) and adds the other seats to the room.
3. The Verifier commits acceptance checks, at least one per ledger line, on `stage-N/verify`, before the Builder has a ready commit.
4. The Builder implements on `stage-N/build`, runs its own full test suite, and posts a handoff card naming the commit.
5. The Verifier builds from a clean clone of that exact commit and runs its checks over the service's public interface, then posts PASS or FAIL.
6. The Falsifier runs its checks on that commit and posts APPROVED or REJECTED. Every finding names a ledger id or quotes the task words and shows that requirement broken while all checks pass; anything else is a note that does not block.
7. Findings go back to the Builder in one card; it fixes them in one commit, which voids earlier verdicts.
8. When PASS and APPROVED name the same commit and checks commit, the Coordinator runs the gate, which merges and writes `ACCEPTED.md`.
9. After five failed rounds on a stage, the Coordinator records the open findings as the outcome and stops. This cap never triggered in the judged run.

Card formats: [protocol/handoff-card.md](protocol/handoff-card.md). Task text longer than BAND's 5,000-character message limit is split into numbered `PART: n/total` messages.

**Objective rule (`mandates-v3`).** When the task states a measurable objective and a way to measure it, the Coordinator adds a ledger line marked `(objective)`. The Builder reads the measuring code first, tries up to five approaches, measures each on many inputs, logs every attempt in `factory/stage-N/attempts.md`, keeps the best and states the measured result in its claim. The Verifier writes a check that runs the measuring method on many inputs and fails only if the result is worse than the starting point the task states; no gain is a note. A second rule says a finding or check about an input or load the task leaves unbounded must show that a real caller would send it, otherwise it is a note. Both rules came from rehearsals (below). Every judged stage has an `attempts.md`.

## Standing it up on another problem

What you need: Band Desktop with the `band` command line, Claude Code, Codex CLI, Docker, Git and Python. Our run machine was a Windows laptop (Band 0.6.3); the seats ran directly on it, not in a Docker sandbox. Docker is used by the Verifier and Falsifier to build the service.

1. **Result repository.** New repository with one setup commit holding `mandates/` (the four files), `protocol/handoff-card.md`, `gate/gate.py` and a `.gitignore` (`.work/`, `__pycache__/`, `*.pyc`). Its hash is the dispatch's base commit.
2. **Seat state.** Give each seat a fresh config folder, never your personal one: one for the Claude seats (a launcher that sets `CLAUDE_CONFIG_DIR` to it, passes `--disable-slash-commands` and sets `ENABLE_CLAUDEAI_MCP_SERVERS=false`), one `CODEX_HOME` per Codex seat, each signed in once. Allow-rules for the Claude seats go in that folder's `settings.json`.
3. **Create the four seats** with the Band command line (`band agent --help` lists the commands; handles of your choice, each with its own working folder set to the result repository, and `--instructions-file` pointing at its mandate; the file must be inside a folder Band allows). Display names must be exactly Coordinator, Builder, Verifier and Falsifier, because `harness check` looks for a mandate file named after each seat as the room shows it.

   | Seat | Runtime | Settings |
   | --- | --- | --- |
   | Coordinator, Builder | Claude Code CLI via the launcher | `--claude-permission-mode auto --claude-context-mode local_config`, model and effort as in the table above |
   | Verifier, Falsifier | Codex app server via a launcher setting `CODEX_HOME` | `--runtime-approval never --runtime-sandbox danger-full-access --runtime-compact-at 120000`, model and effort as above |

   All with `--runtime-auth subscription`. The default Codex sandbox blocked Docker, which is why we used full access (see risks below).
4. **Ping room.** Create a room as the Coordinator (the human account cannot create a room from the command line) and ask every seat for its model id; ask the Codex seats to run `docker version`. Check the answers against your table and list which tools, skills, connectors and memory each seat can see.
5. **Dispatch.** Create the run room the same way, then post one dispatch message mentioning only the Coordinator (`band room send <room> "<text>" --mention <participant id>`). The message must stay under 5,000 characters; name task files by path instead of pasting them.
6. **Between stages.** After a stage's `ACCEPTED.md` exists, run the official check on a clean clone in a new output folder, then dispatch the next stage with the accepted commit as its base.
7. **After the run.** `python -m harness usage <repo> --home <each seat's config folder> --out usage.json`, download the room from the Band console unchanged as `room.json`, run `python -m harness check <repo> --track <track>`. On Windows set `PYTHONUTF8=1` for `harness check`, otherwise it fails to read `room.json`.

Keep the laptop plugged in and set not to sleep, and Docker running; both stopped earlier runs.

## Risks we accepted, said plainly

- **The Codex seats run with full access** (`danger-full-access`, approval never) on a team member's personal laptop. The Claude seats use an allow-list instead. If you stand this up, use a dedicated machine.
- **Codex adds its own skills and plugins to each home folder.** A ping showed 4, later 17 (for example `imagegen`, `openai-docs`, `skill-creator`), not ours, and we could not remove them without breaking Codex. The participant guide counts a loaded skill as mandate. Whether this breaks the rules is **unverified**. The Claude seats loaded no skills, plugins or memory files.
- **Account connectors leaked into the Builder.** A ping showed the Builder could see the claude.ai account connectors of the signed-in person (mail, calendar, drive, docs, sheets, slides). We set `ENABLE_CLAUDEAI_MCP_SERVERS=false` in the launcher and deleted the synced skills and plugins folders; a fresh ping then showed no connectors. That setting is not one we found documented, so the fix is **unverified** beyond that ping. Always ping every seat and list what it can see before a run.
- **The Falsifier's usage limit and the Builder's usage limit stop a stage** and nothing restarts the seats by itself (see below).

## The judged run

Exposure track, one room, one result repository, 4 stages. Times IST. Elapsed includes waiting for usage limits to reset. The official check was run after each stage on a clean clone, isolated mode.

| Stage | Dispatched | Gate accepted | Accepted commit | Elapsed | Falsifier rejections | Human resume |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Dec 19 14:13 | Dec 19 15:43 | `380a867` | about 1 h 30 min | 1 round, 8 findings | none |
| 2 | Dec 19 21:18 | Dec 20 07:23 | `61932e9` | about 10 h (Claude limit from about 23:29, reset 02:00, resumed 06:55) | 2 rounds, 5 findings then 1 | Dec 20 06:55 |
| 3 | Dec 20 08:22 | Dec 20 13:13 | `e31d423` | about 4 h 50 min (ChatGPT limit from about 11:00, reset 12:18) | 1 round, 1 finding | Dec 20 12:31 |
| 4 | Dec 20 23:06 | Dec 21 11:58 | `8fa9b81` | about 12 h 50 min (Claude limit from 02:56, reset 03:40, resumed 11:18) | 1 round, 2 findings | Dec 21 11:18 |

Taking out the waits, the seats were working about 1.5 h on stage 1, 2.7 h on stage 2, 3.3 h on stage 3 and 4.5 h on stage 4 (our arithmetic from the times above; the cards do not time each turn). Between the acceptance of stage 3 (13:13) and the stage 4 dispatch (23:06) the factory waited about 10 hours for the next dispatch.

**Human input.** 7 messages in `room.json`: the 4 dispatches and 3 resumes. The resume text was the same each time: "Continue. Your last turn ended on a usage limit that has now reset; resume from your last card and the files in factory/stage-N/." It carried no hints. Seats do not retry after a usage-limit error, so without a message they stay idle. An organiser said in the BAND Discord on Dec 20 that a plain "continue" after an infrastructure failure is ops recovery, not steering; we posted our wording there for confirmation and have not seen the answer, so treat this as **unconfirmed**.

**First attempt.** We stopped the first judged attempt about five minutes in, before any build, to redo the seat setup. The room in `room.json` is the second attempt, which ran to the end.

**Independent check.** `harness run --track exposure --repo <clean clone> --stage N --mode isolated` gave: stage 1 passes after stage 1; stages 1 and 2 pass after stage 2; stages 1 to 3 after stage 3; stages 1 to 4 after stage 4, highest contiguous stage 4. The tool says it runs only a portion of the tests applied before judging. One run of the stage 3 check said "stage 0" because Docker Desktop was not running on the laptop; after restarting Docker it passed.

### Bad work caught in the judged run

Each row: a build the Verifier passed and the Falsifier rejected. Cards are in `factory/stage-N/`.

| Stage | Rejected commit | What was wrong | Fixed in |
| --- | --- | --- | --- |
| 1 | `0851056` | 8 findings; the fix added tests for boundary values, every range, exact `has_more` and two of the task's rules | `380a867` |
| 2 | `b7b7a7e` | 5 findings; among them a release version given as an array returned a server error instead of a validation error | `35cf0e5` |
| 2 | `35cf0e5` | no test that a JSON number or other non-string is never taken as a version | `61932e9` |
| 3 | `34b2d30` | a mutant survived: no check showed that a valid package name of up to 64 characters is accepted in every ecosystem | `e31d423` |
| 4 | `3f093df` | two findings: no check that a `since` value of 0 means day 0, and no checks that an amendment's severity and ranges are each validated whatever else it carries | `8fa9b81` |

In every case the Builder fixed the findings in one commit and the Verifier and Falsifier then passed the new commit; the gate merged it. Most rework commits were tests only; stage 2's first rework also fixed behaviour. So the Falsifier's main value here was making the checks and tests complete, not rewriting the product.

## Measured cost

Subscription plans, no per-token bill, so money is **not measured**. Tokens come from `python -m harness usage` over the judged seats' own config folders (`usage.json`). Whether it counted only this run's sessions is **unverified**; its first timestamp is the stage 1 dispatch.

| Model | Seats | Output tokens | Cache reads |
| --- | --- | --- | --- |
| `claude-sonnet-5-5` | Coordinator | 170,127 | 21.3M |
| `claude-opus-5-5` | Builder | 715,003 | 138.9M |
| `gpt-6.2-sol` | Verifier and Falsifier | 199,452 | 169.2M |

Cache reads dominate because seats re-read their context every turn. The Builder is the biggest spender: about 142K output tokens in stage 1 alone, and more in later stages. The two plans' 5-hour windows were the real limit: the Claude plan ran out twice and the ChatGPT plan once. If we did it again we would split the seats over more plans or start a stage only just after a reset, and add a way to retry a seat after a limit that does not count as a human message.

## Practice runs and rehearsals

- **Toy-track runs (unscored), three on the laptop and one on Aman's machine.** They produced the mandate rules in `mandates-v2`: one commit and one card per round, one standard mutation tool, a finding must break a ledger requirement, and the gate run by the Coordinator. Per stage the later runs took 17 to 73 minutes (73 including a 55-minute sleep); the all-Claude first run took 1 h 48 min for stage 1 alone and about 269K output tokens, against about 190K for two full stages in a later run. These numbers are from `runs/` in our private factory repository, not this one.
- **Rehearsal 1** (a made-up task with a measurable score, not the real spec): unfinished because the laptop slept, but it showed that a task longer than 5,000 characters splits correctly and that the objective rule works. It also showed both checkers rejecting a build over an absurd input size the task never bounded, which led to the unbounded-input rule.
- **Rehearsal 2** (same task, `mandates-v3` draft): accepted after one failed round in about 54 minutes, six findings, none about absurd sizes.

## What failed or surprised us

- A seat created without the "ask the user" tool could not be woken by BAND.
- A permission prompt in a seat stalls a run and a human approval counts as steering. Allow-lists on the Claude seats and approval `never` on the Codex seats fixed it.
- The default Codex sandbox blocked Docker.
- Laptop sleep killed Band Desktop and Docker and stalled practice runs. We set the power plan to never sleep on AC.
- BAND refused some room commands from our tooling at times ("Band access on this computer does not allow this command", earlier "must come from a person"); it cleared by itself or after restarting Band Desktop. Cause **unverified**.
- The agent limit is 20 and stopped agents count; the command line cannot delete agents, so we deleted old practice seats in Band Desktop.
- Seat display names must equal the mandate file names for `harness check`, so the handles carry the `j-` prefix and the display names are the plain seat names.
- After a usage-limit error seats stay idle until someone posts a message.

## What the humans did

Team decisions are logged in `docs/DECISIONS.md` of our private factory repository.

| Who | What |
| --- | --- |
| Harsh | The mandates, the card protocol, the gate and its tests, the banned-terms check, the Codex seat setup and model choices, the objective and unbounded-input rules (`mandates-v3`), the judged-run runbook, the laptop run machine, the rehearsals and the judged run (dispatches and resumes), this repository. |
| Aman | BAND notes and a full read of the organisers' pages and forum, the first run machine and seats, the watchdog, the first practice run and the fixes from it, the result-repository setup script and dispatch templates, reviews of the runbook and the mandate changes (including the "no gain is a note" rule), the presentation and video. |
| meghandra | Was assigned the gate and the banned-terms list; both moved to Harsh when they left the team on Dec 15. |

Both of us used AI coding assistants to write the factory tooling and to draft this file. During the judged run, the dispatches and three resumes above are the only things either of us posted to the room.

## Not covered

- Whether low reasoning effort on the Verifier holds up on harder tasks; it passed all four stages with it.
- Whether the organisers accept our three resumes as ops recovery, and whether Codex's own built-in skills count as mandate (both **unconfirmed**).
- The room event limit for our event; the judged room holds 3,943 messages.

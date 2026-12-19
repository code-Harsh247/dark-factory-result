# Handoff cards

Every message between seats is one of four cards. A card from a seat that does not follow its template is ignored and answered with a request to resend it. The human's dispatch is never sent back: a task given in plain words is a valid dispatch, and the coordinator takes the repository path and card folder from it.

## Before the dispatch (setup, done once by a person)

The repository the seats commit to starts with one commit on `main` holding `mandates/`, `protocol/`, `gate/` and a `.gitignore` that lists `.work/` and `__pycache__/`.

## Where each seat works

All seats share one repository, so nobody switches its checked-out branch:

- The repository's own folder stays on `main`. Card files are written there, under the card folder, by absolute path. Seats do not commit them: the gate commits the stage's cards when it accepts.
- A seat that writes or runs code does so in its own worktree, `.work/<seat>` inside the repository. The first time: `git worktree add -b <branch> .work/<seat> main`. For a later stage, inside the same worktree: `git switch -c <new branch> main`.
- Commit as yourself: `git -c user.name=<Seat> -c user.email=<seat>@factory.invalid commit ...`.
- The card folder is `factory/` unless the dispatch names another.

## Common rules

1. **One field per line**, written `KEY: value`, keys in capitals, in the order shown. List fields (`COMMANDS`, `FINDINGS`, `FILES`) take one `- ` item per line underneath. Lines marked *(optional)* may be left out.
2. **Every card names a commit** in `COMMIT`, as the full 40-character hash. Short hashes are for people, never for cards.
3. **Invalidation rule: any new commit invalidates all verdicts on earlier commits.** A verdict counts only while its `COMMIT` is still the head of the stage branch. The gate checks this; nobody argues it.
4. **Evidence, not assertion.** A claim that something works lists the command that shows it and its exit code. A claim with no command is treated as unverified.
5. **Handoffs carry the whole task.** Every handoff card pastes the complete task and requirements after its `TASK:` line: the text of `TASK.md`, which is the dispatch text followed by the full text of the stage's requirements when the dispatch named them by file. Pointing at a file, an earlier message or "the room" is never enough. Logs and reports may still live in files named under `FILES`.
6. **Long cards are split, never shortened.** A card too long for one message is sent as numbered parts. Each part repeats the header lines down to `COMMIT` and adds `PART: <n>/<total>`; the task text continues from where the previous part stopped. The receiver acts only once it holds every part.
7. **Seats are addressed by their literal `@handle`** as the room shows it, in `TO` and in the message itself.
8. **Every card is also saved as a file** in the card folder the dispatch names, as `stage-<N>/<NN>-<card>-<seat>.md` (`NN` = 01, 02, … in the order posted; a split card is saved once, whole). The file and the room message must match. The gate reads the files, never the room.

Allowed `SEAT` values: `human`, `coordinator`, `builder`, `verifier`, `falsifier`, `gate`. The gate is a script: it writes files and never posts in the room.

---

## 1. Dispatch card

Posted by a human to the coordinator. It is the only human input in a run: nothing is sent after it.

```
CARD: dispatch
SEAT: human
TO: @<coordinator handle>
STAGE: <N, or a range such as 1-4 when every stage is dispatched at once>
COMMIT: <commit the run starts from>
REPO: <absolute path of the repository the seats commit to>
CARDS: <folder, inside that repository, for card files and acceptance records>
TASK:
<the task text exactly as given, unchanged, everything below this line>
```

When several stages are dispatched at once, the task names one requirements source per stage. The coordinator opens a stage's requirements only when that stage starts, and never before the previous stage's deliverable is final.

Example:

```
CARD: dispatch
SEAT: human
TO: @Coordinator
STAGE: 1-4
COMMIT: 0d4c2a9e8b7f6a5d4c3b2a1908f7e6d5c4b3a291
REPO: /home/team/work/result
CARDS: factory
TASK:
Build the service described in the four stage files below, one stage at a time,
each stage in its own folder copied forward from the one before.
Stage 1: /home/team/work/challenge/spec/stage-1.md
Stage 2: /home/team/work/challenge/spec/stage-2.md
Stage 3: /home/team/work/challenge/spec/stage-3.md
Stage 4: /home/team/work/challenge/spec/stage-4.md
```

---

## 2. Handoff card

Passes work from one seat to another. Two kinds:

- `KIND: assign`: the coordinator gives a seat its work for the stage.
- `KIND: ready`: the builder says a commit is ready to be checked.

```
CARD: handoff
KIND: assign | ready
SEAT: <who posts it>
TO: <@handle, @handle>
STAGE: <N>
REPO: <absolute path of the repository>
CARDS: <card folder, relative to the repository>
COMMIT: <for assign: the commit to start from; for ready: the commit to check>
LEDGER: <requirement ids in scope, e.g. R1, R2, R5>
CLAIM: <one sentence: what this commit does>                (ready only)
COMMANDS:                                                     (ready only)
- `<command>` -> exit <code>
FINDINGS:                                                     (assign only, when sending work back)
- <finding copied from the verdict card, with its repro>
FILES:                                                        (optional)
- <path>
TASK:
<the complete task and requirements for this stage, pasted unchanged, then the
requirement ledger in full>
```

`COMMANDS` on a `ready` card must include the build, the start of the service and the builder's own checks, each run on that exact commit.

Example (`ready`; the task text is cut short here only to keep the example readable; a real card pastes all of it):

```
CARD: handoff
KIND: ready
SEAT: builder
TO: @Verifier, @Falsifier
STAGE: 2
REPO: /home/team/work/result
CARDS: factory
COMMIT: 5d08ac9f31c2b7e04a6d8e1f2c3b4a5968d7e6f1
LEDGER: R1, R2, R3, R4
CLAIM: Implements R1 to R4; R2 boundary cases fixed since e2b4a17.
COMMANDS:
- `docker build -t svc stage-2` -> exit 0
- `docker run -d -p 8080:8080 svc` -> exit 0
- `<builder's own checks>` -> exit 0
TASK:
<complete stage 2 task, pasted unchanged>
LEDGER R1: <requirement> | source: "<quoted task words>"
LEDGER R2: ...
```

---

## 3. Verdict card

Posted by the verifier or the falsifier about exactly one commit. **The gate parses this card**, so its fields are fixed and it never carries the task.

```
CARD: verdict
SEAT: verifier | falsifier
TO: <@handle, @handle>
STAGE: <N>
COMMIT: <the commit judged>
CHECKS_COMMIT: <head of stage-<N>/verify that was run>   (required with PASS and with APPROVED)
VERDICT: PASS | FAIL            (verifier)
VERDICT: APPROVED | REJECTED    (falsifier)
COMMANDS:
- `<command>` -> exit <code>
FINDINGS:                        (required when FAIL or REJECTED)
- <ledger id or check>: <what is wrong> | repro: `<command>`
FILES:                           (optional)
- <path to the full report>
```

Rules:

- The verifier may only say `PASS` or `FAIL`; the falsifier only `APPROVED` or `REJECTED`. Any other value makes the card malformed.
- Every finding carries a `repro:` command that shows the failure on its own.
- A `PASS` or `APPROVED` names `CHECKS_COMMIT`: the head of `stage-<N>/verify` that the seat ran or attacked. Both cards must name the same one, and it must still be the head. It may change only `acceptance/stage-<N>/`; the gate merges it with the accepted commit, which may change only `stage-<N>/`.
- The gate reads `SEAT` and `VERDICT` without regard to case, and ignores a code fence around a card.
- A seat may withdraw one of its findings only by posting a new verdict card for the same commit that says why.

Example (falsifier):

```
CARD: verdict
SEAT: falsifier
TO: @Coordinator, @Builder
STAGE: 2
COMMIT: 5d08ac9f31c2b7e04a6d8e1f2c3b4a5968d7e6f1
CHECKS_COMMIT: 1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d
VERDICT: REJECTED
COMMANDS:
- `git diff --stat <last-accepted>..5d08ac9 -- <test folder>` -> exit 0
- `<revert-and-rerun command>` -> exit 0
- `<mutation run command>` -> exit 1
FINDINGS:
- R3: acceptance checks still pass with R3's code reverted | repro: `<revert-and-rerun command>`
- R4: 1 mutant survived (bound check changed) | repro: `<single mutant command>`
FILES:
- factory/stage-2/falsifier-report.md
```

---

## 4. Acceptance record

Written by the gate script, never by a seat, when it accepts a commit. Saved as `stage-<N>/ACCEPTED.md` in the card folder. The gate posts nothing: the coordinator pastes the record into the room, unchanged, as its next message.

```
CARD: acceptance
SEAT: gate
STAGE: <N>
COMMIT: <the accepted commit>
CHECKS_COMMIT: <the accepted checks>
VERIFIER: <path to the verifier's PASS card>
FALSIFIER: <path to the falsifier's APPROVED card>
CHECKS:
- <check>: <result>
OPEN: <findings left open, or none>
MERGE: gate
AT: <UTC timestamp>
```

`MERGE: gate` means only the gate merges this commit, and it merges without squashing or rebasing so every seat's commit stays in the history. When the gate rejects, it writes no record and exits non-zero with the reason; the coordinator posts that reason.

Example:

```
CARD: acceptance
SEAT: gate
STAGE: 2
COMMIT: 8c1e07d4b2a9f6e3d1c0b8a7f5e4d3c2b1a09f8e
CHECKS_COMMIT: 1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d
VERIFIER: factory/stage-2/09-verdict-verifier.md
FALSIFIER: factory/stage-2/10-verdict-falsifier.md
CHECKS:
- verdicts name the same commit: yes
- commit is head of the stage branch: yes
- working tree clean: yes
OPEN: none
MERGE: gate
AT: 2026-12-18T20:08:00Z
```

---

## Reading the examples together

In the examples above, the falsifier rejected `5d08ac9…` on stage 2, so that commit can never be accepted: any fix is a new commit, and verdicts on `5d08ac9…` no longer count. The accepted commit is `8c1e07d…`, because its acceptance record cites a verifier PASS card and a falsifier APPROVED card that both name it, and the gate found it at the head of the stage branch with a clean tree.

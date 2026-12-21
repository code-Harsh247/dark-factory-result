CARD: handoff
KIND: assign
SEAT: coordinator
TO: @justharsh2407/j-builder
STAGE: 4
REPO: C:/band-work/judged-result-2
CARDS: factory
COMMIT: 3f093dfadd7ef78d4a0e0999d82d588af5cba089
LEDGER: R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R12, R13, R14, R15
NOTE: Round 1 rework. Falsifier REJECTED 3f093dfadd7ef78d4a0e0999d82d588af5cba089 (card factory/stage-4/06-verdict-falsifier.md). Verifier PASS on that commit is factory/stage-4/04-verdict-verifier.md. Fix both open findings in ONE new commit on stage-4/build, with tests that fail without the fix, then post a ready card. Open findings: (1) R5: defaulting a valid numeric zero `since` to the flag day passes existing checks. Publish on day 0, then flag with {"day": 1, "since": 0}; the candidate returns exploited_day 0, a variant returns 1. Repro: python factory/stage-4/falsify.py case since-zero-defaults. (2) R2: bypassing severity validation when ranges are present passes existing checks. Amend with valid ranges and severity 101; the candidate returns 422, a variant returns 200. Repro: python factory/stage-4/falsify.py case only-severity-or-ranges. Build on the current head 3f093df. Any new commit invalidates earlier verdicts. Identical complete card text: C:/band-work/judged-result-2/factory/stage-4/07-handoff-coordinator.md
TASK:
Build stage 4 of this service. This message is the only human input: ask nobody anything.

Result repository (absolute path): C:/band-work/judged-result-2
Card folder, inside that repository: factory
Commit to start from: 489e8fa10c09c4dfba0657ba9157112ecc08cb80 (stage 3 is accepted there)
Deliverable folder: stage-4/, holding source, a Dockerfile and RUN.md. Start it as a copy of stage-3/ and extend the copy; leave stage-3/ and every earlier stage unchanged.
Team: @justharsh2407/j-builder, @justharsh2407/j-verifier, @justharsh2407/j-falsifier (already in this room).

Checking tool (the verifier runs it, in this strictest mode, from Git Bash on this machine):
MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 &amp;&amp; ~/harness-venv/bin/python -m harness run --track exposure --repo &lt;clean clone as a /mnt/c/... path> --stage 4 --mode isolated --out /mnt/c/band-work/checks/&lt;new name>'

Stage 4 requirements are in the file /c/band-work/starfield-buildathon-2026/challenges/exposure/spec/stage-4.md. Read the whole file and follow it in full.

Objective and measuring code: the service is scored by simulated quarters, and a service that only does what the spec's starting policy says scores 0. The simulator that plays a quarter against a running service is /c/band-work/starfield-buildathon-2026/challenges/exposure/test/world_4.py (make_quarter, World, audit), and /c/band-work/starfield-buildathon-2026/challenges/exposure/test/held.py turns a quarter's loss into a score. Treat the score as the stated objective with these files as its measuring code, as your mandates describe. Open these files when the stage starts.

NOTE: stage-4.md says the requirements of stages 1 to 3 continue to apply; their full texts are in C:/band-work/judged-result-2/factory/stage-1/TASK.md, factory/stage-2/TASK.md and factory/stage-3/TASK.md (sections "REQUIREMENTS"). Named sections such as "Reading the past" refer to stage-3.md.

----- STAGE 4 REQUIREMENTS (full text of /c/band-work/starfield-buildathon-2026/challenges/exposure/spec/stage-4.md) -----

# Exposure — Stage 4: revisions, late scans and accepted risk

The requirements of stages 1 to 3 continue to apply, with the changes below. Numbered
section references such as §3 and §9 refer to `stage-1.md`; named sections such as "Reading
the past" refer to `stage-3.md`.

This stage has six parts. The feed amends and withdraws advisories, and a new severity moves
fix-by days. The feed can learn late that an advisory has been exploited. A scan can arrive
late and change what the service knew about earlier days, and the operations team can read
what it knew about a day at an earlier time. A team can accept the risk of an exposure until
a day. And a team may fail to carry out an upgrade of a plan.

## Amendments and withdrawals

```
POST /advisories/{advisory_id}/amendments      feed
{"day": 12, "ranges": [{"introduced": "1.0.0", "fixed": "1.3.0"}], "severity": 85}
→ 200 {"advisory": {...}}

POST /advisories/{advisory_id}/withdrawal      feed
{"day": 14}
→ 200 {"advisory": {...}}
```

An amendment carries `day` and at least one of `ranges` and `severity`, each as in §7. From
then on, the advisory has the new values. A withdrawal carries `day` only. From then on, the
advisory exposes nothing. Both take an `Idempotency-Key` as in §12. Amending, withdrawing or flagging (§7) a withdrawn advisory
is `409 withdrawn`.

The advisory record shows its current `ranges` and `severity`, and always carries
`amended_day` (the day of its last amendment, or `null`) and `withdrawn_day` (or `null`).

## Exploits found late

```
POST /advisories/{advisory_id}/exploited      feed
{"day": 30, "since": 24}
→ 200 {"advisory": {..., "exploited_day": 24}}
```

A flag may carry `since`: the day from which the advisory has been exploited, an integer from
0 to the flag's `day`. Anything else is `422 validation_failed`. A `since` earlier than the
advisory's `published_day` is `409 before_publication`. The advisory's `exploited_day`
becomes `since`; without it, the flag's `day`, as in §7.

## Exposures over time

What a deployment runs and what an advisory covers can now change for earlier days, so §1
rule 2, §9 and rule 5 are restated by moment. Requests are ordered by `day`, and requests
with the same `day` by the order the service accepted them.

- A deployment runs, at a moment, what its last scan up to that moment reported.
- An advisory has, at a moment, the `ranges` and `severity` of its last amendment up to that
  moment, or those it was published with. It covers nothing before its publication or after
  its withdrawal.
- An exposure of a deployment to an advisory runs from the moment rule 2 starts to hold until
  the moment it stops. Its `opened_day` is the day of its first moment.

Rule 5 becomes: an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the
advisory's `severity` on the day read: the highest accepted `day`, or `as_of`.

An open exposure is one that holds now. "Reading the past" shows each day as it is known
now, including what a late scan received afterwards says about it.

## Late scans

A scan's `day` may be up to 14 lower than the highest accepted `day`. Any lower is
`409 stale_time`. Every other request keeps §3's rule. A scan with a lower `day` than another
scan of the same deployment changes what that deployment runs only until the later scan.
`last_scan_day` is the highest `day` among the deployment's scans.

## Reading what was known

`GET /exposures` and `GET /summary` also accept `known` together with `as_of`: a day from
`as_of` up to the highest accepted `day`. Anything else, or `known` without `as_of`, is
`422 validation_failed`, checked after `as_of`. With `known`, the response shows day `as_of`
as the service knew it at the end of day `known`: as if the only requests made were those it
accepted before it first accepted a request with a `day` greater than `known`.

## Accepted risk

```
POST /acceptances       team (own deployments), ops
{"deployment_id": "d1", "advisory_id": "A1", "until": 40, "day": 12}
→ 201 {"acceptance": {"deployment_id": "d1", "advisory_id": "A1", "from": 12, "until": 40}}
```

`until` is a day, at least `day`. An unknown deployment, or another team's to a team, is
`404 not_found`. An advisory to which the deployment has no open exposure, including an
unknown one, is `409 not_exposed`. An acceptance is idempotent as in §12.

An exposure is **accepted** on a day when an acceptance of its deployment and advisory has
`from` at most that day and `until` at least that day. Every exposure record carries
`accepted_until`: the highest `until` among the acceptances covering the day read, or
`null`. On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0.
Rule 4 does not count an exposure accepted on the plan's day.

## Upgrades that fail

A team may fail to carry out an upgrade of a plan. The deployment then runs what it ran
before, and the scanner reports a change only when there is one (§8).

## Upgrades

`POST /_test/import` also accepts a document exported by the stage-3 service. Its advisories
were never amended or withdrawn, there are no acceptances, and the quarter continues from
where the export left it. A response completed before the export is repeated exactly as it
was. After such an import, a scan dated before the highest `day` the document records is
`409 stale_time`, and `known` must also be at least that day; earlier is
`422 validation_failed`.

## A starting policy

The policy of stage 3 applies, with every open exposure accepted on the plan's day left off
the list.

LEDGER:
R1: Requirements of stages 1 to 3 (factory/stage-N/LEDGER.md) continue to apply with the changes below; stage-4/ starts as a copy of stage-3/; stage-3/ and earlier stages stay unchanged | source: "The requirements of stages 1 to 3 continue to apply, with the changes below."
R2: POST /advisories/{id}/amendments (feed): day plus at least one of ranges, severity (as §7); from then on new values; Idempotency-Key; amending, withdrawing or flagging a withdrawn advisory is 409 withdrawn | source: "An amendment carries `day` and at least one of `ranges` and `severity`"
R3: POST /advisories/{id}/withdrawal (feed): day only; from then on the advisory exposes nothing; Idempotency-Key | source: "A withdrawal carries `day` only. From then on, the advisory exposes nothing."
R4: Advisory record shows current ranges and severity and always carries amended_day (last amendment day or null) and withdrawn_day (or null) | source: "always carries `amended_day`"
R5: Exploited flag may carry `since`: integer 0..flag day else 422; since before published_day is 409 before_publication; exploited_day becomes since, else the flag's day | source: "The advisory's `exploited_day` becomes `since`"
R6: Exposures over time restated by moment: requests ordered by day, equal days by acceptance order; deployment runs what its last scan up to that moment reported; advisory has ranges/severity of last amendment up to that moment (or as published), covers nothing before publication or after withdrawal; exposure runs from when rule 2 starts to hold until it stops; opened_day = day of first moment | source: "Requests are ordered by `day`, and requests with the same `day` by the order the service accepted them."
R7: fix_by = opened_day plus the days of §9 for the advisory's severity on the day read (highest accepted day, or as_of); "Reading the past" shows each day as known now, including what late scans say about it | source: "an exposure's `fix_by` is its `opened_day` plus the days §9 gives for the advisory's `severity` on the day read"
R8: Late scans: a scan's day may be up to 14 lower than the highest accepted day, lower is 409 stale_time; other requests keep §3's rule; a scan with lower day than another scan of the same deployment changes what runs only until the later scan; last_scan_day is the highest day among the deployment's scans | source: "A scan's `day` may be up to 14 lower than the highest accepted `day`."
R9: `known` query (with as_of) on GET /exposures and GET /summary: a day from as_of up to highest accepted day, else (or without as_of) 422 checked after as_of; shows day as_of as the service knew it at the end of day `known`: as if only requests accepted before it first accepted a request with day greater than known were made | source: "as if the only requests made were those it accepted before it first accepted a request with a `day` greater than `known`."
R10: POST /acceptances (team own deployments, ops): {deployment_id, advisory_id, until, day}, until >= day; 201 {"acceptance": {deployment_id, advisory_id, from(=day), until}}; unknown/other-team deployment 404; no open exposure for that advisory (incl. unknown advisory) 409 not_exposed; idempotent per §12 | source: "An advisory to which the deployment has no open exposure, including an unknown one, is `409 not_exposed`."
R11: Accepted exposure semantics: accepted on a day when an acceptance has from <= day <= until; exposure records carry accepted_until (highest until among acceptances covering the day read, or null); while accepted, exposure is not overdue and weight is 0 (also in summary risk); rule 4 does not count an exposure accepted on the plan's day | source: "On a day it is accepted, an exposure is not `overdue` and its weight (§11) is 0."
R12: Upgrades that fail: a team may fail to carry out a plan upgrade; the deployment then runs what it ran before and the scanner reports a change only when there is one (service must not assume plan upgrades happened; only scans change what runs) | source: "The deployment then runs what it ran before"
R13: POST /_test/import also accepts a stage-3 export: advisories never amended/withdrawn, no acceptances, quarter continues, earlier completed responses repeated exactly; afterwards a scan dated before the highest day the document records is 409 stale_time, and `known` must be at least that day else 422 | source: "`POST /_test/import` also accepts a document exported by the stage-3 service."
R14: Starting policy of stage 3 applies with every open exposure accepted on the plan's day left off the list (baseline only) | source: "with every open exposure accepted on the plan's day left off the list."
R15 (objective): plans minimise quarter loss beating the starting policy (policy-only scores 0), with amendments, late scans, acceptances and failed upgrades in play | source: "a service that only does what the spec's starting policy says scores 0" (objective) measured by: C:/band-work/starfield-buildathon-2026/challenges/exposure/test/world_4.py (make_quarter, World, audit) and C:/band-work/starfield-buildathon-2026/challenges/exposure/test/held.py (quarter_score, score)
ASSUMPTION (R6/R9): history is kept as an ordered log of accepted requests (day, acceptance order) from which any day, and any `known` prefix, can be recomputed; late scans and amendments can revise earlier days.
ASSUMPTION (R12): the plan itself changes nothing a deployment runs (unchanged from §10); only scans do.

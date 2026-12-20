CARD: handoff
KIND: assign
SEAT: coordinator
TO: @justharsh2407/j-builder
STAGE: 3
REPO: C:/band-work/judged-result-2
CARDS: factory
COMMIT: 34b2d3041d1a9c4215388d87fe6906ed4871fb36
LEDGER: R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11
NOTE: Round 1 rework. Fix the finding in ONE new commit on stage-3/build; any new commit voids verdicts on 34b2d30. It is from the falsifier's REJECTED card (factory/stage-3/06-verdict-falsifier.md); the verifier gave PASS with no findings (factory/stage-3/04-verdict-verifier.md). The service already returns 201; the gap is a missing test, so add a check that detects the mutant, keep all earlier work, then post a new ready card. Identical complete card text: C:/band-work/judged-result-2/factory/stage-3/07-handoff-coordinator.md
FINDINGS:
- R1/R2: Rejecting requirement package names at the valid 64-character boundary passes the existing checks while POST /releases returns 422 instead of 201 for a valid requirement. The unaltered candidate returns 201. | repro: `python factory/stage-3/falsify.py case requirement-name-max`
TASK:
Build stage 3 of this service. This message is the only human input: ask nobody anything.

Result repository (absolute path): C:/band-work/judged-result-2
Card folder, inside that repository: factory
Commit to start from: bdc1f421a965492c8b952962e333bfc7d8c00915 (stage 2 is accepted there)
Deliverable folder: stage-3/, holding source, a Dockerfile and RUN.md. Start it as a copy of stage-2/ and extend the copy; leave stage-2/ and every earlier stage unchanged.
Team: @justharsh2407/j-builder, @justharsh2407/j-verifier, @justharsh2407/j-falsifier (already in this room).

Checking tool (the verifier runs it, in this strictest mode, from Git Bash on this machine):
MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 &amp;&amp; ~/harness-venv/bin/python -m harness run --track exposure --repo &lt;clean clone as a /mnt/c/... path> --stage 3 --mode isolated --out /mnt/c/band-work/checks/&lt;new name>'

Stage 3 requirements are in the file /c/band-work/starfield-buildathon-2026/challenges/exposure/spec/stage-3.md. Read the whole file and follow it in full.

Objective and measuring code: the service is scored by simulated quarters, and a service that only does what the spec's starting policy says scores 0. The simulator that plays a quarter against a running service is /c/band-work/starfield-buildathon-2026/challenges/exposure/test/world_3.py (make_quarter, World, audit), and /c/band-work/starfield-buildathon-2026/challenges/exposure/test/held.py turns a quarter's loss into a score. Treat the score as the stated objective with these files as its measuring code, as your mandates describe. Open these files when the stage starts.


----- STAGE 3 REQUIREMENTS (full text of /c/band-work/starfield-buildathon-2026/challenges/exposure/spec/stage-3.md) -----

# Exposure — Stage 3: dependencies and reading the past

The stage-1 and stage-2 requirements continue to apply, with the changes below. Numbered
section references such as §3 and §10 refer to `stage-1.md`; named sections such as
"Versions" refer to `stage-2.md`.

This stage has three parts. A release says which versions of other packages it works with.
Exposures say which top-level packages bring the vulnerable one in. And the operations team
can read deployments, exposures and the summary as they stood at the end of an earlier day.

## Requirements

A release may carry `"requires"`: a list of up to 10 requirements, each naming another
package of the same ecosystem and a range of its versions:

```json
{"ecosystem": "wren", "package": "app", "version": "2.1.0", "day": 3,
 "requires": [{"package": "libz", "range": {"introduced": "1.2.0", "fixed": "2.0.0"}}]}
```

A release without `requires` requires nothing. Ranges are as in §3, in the ecosystem's order
("Versions"). A requirement names a package other than the release's own, at most once per
release. The package it names need not have a release yet. The release record always shows
`requires`, `[]` when there is none.

A package **requires** another on a deployment when the release of the version the deployment
runs lists it. The requirement **holds** when the deployment runs the required package at a
version inside the requirement's range.

## Top-level packages

A package a deployment runs is **top-level** when no other package the deployment runs
requires it. Every exposure gains `via`: the top-level packages from which the exposure's
package can be reached by following requirements between packages the deployment runs,
including the package itself when it is top-level. Each is named by its package name, in
package order, without repeats; the list is empty when no top-level package reaches it.

```json
{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "wren", "package": "libz",
 "version": "1.4.0", "via": ["api", "worker"], ...}
```

## Plans

Rule 3 of §1 gains a third sentence, and rule 4 is replaced:

3. … After a deployment's upgrades in a plan are carried out together, every requirement of
   an upgraded package holds, and so does every requirement on an upgraded package.
4. A plan's upgrades take fewer than `slots` slots only when no set of upgrades of one
   deployment, which rule 3 allows to be added to the plan together, would close an open
   exposure.

A deployment's upgrades on one day are carried out at the same time.

For example, a deployment runs `libz`, `api` and `worker` at `1.0.0`. Both clients require
`libz` below `1.1.0`, and an advisory covers `libz` below `1.1.0`. The released `api 2.0.0`
requires `libz` at `1.1.0` or newer. The released `worker 2.0.0` requires `libz` from
`1.1.0` up to, but excluding, `2.0.0`. When the deployment has a window and three slots are
available, moving both clients to `2.0.0` and `libz` to `1.1.0` together closes the exposure,
so rule 4 requires a plan that takes fewer than three slots to close it. Moving to the also
released `libz 2.0.0` would break the worker's requirement. With two slots no set fits, and
the exposure may stay open.

## Reading the past

`GET /exposures` and `GET /summary` accept an `as_of` query parameter: a day, an integer from
0 to the highest accepted `day`. Anything else is `422 validation_failed`, checked after
`limit` and `after`.

With `as_of`, the response shows the fleet as it stood at the end of that day, after every
request whose `day` was at most `as_of`, and nothing later:

- The exposures are those open at the end of that day, with the `version` and `via` they had
  then. `exploited` is whether the advisory's `exploited_day` is at most `as_of`, and
  `overdue` whether `as_of` is greater than `fix_by`.
- The summary's `day` is `as_of`, and its counts and `risk` are worked out from those
  exposures with weights on that day (§11).

Every other query parameter of `GET /exposures` applies as without `as_of`.

`GET /deployments/{deployment_id}` accepts `as_of` too, with the same rule, and shows the
deployment as it stood at the end of that day: the criticality and windows it had then, what
its latest scan up to that day reported, and that scan's `day` as `last_scan_day` (`null`
when there was none).

## Upgrades

`POST /_test/import` also accepts a document exported by the stage-2 service. Its releases
require nothing, every package keeps its ecosystem, and the quarter continues from where the
export left it. A response completed before the export is repeated exactly as it was. After
such an import, `as_of` must also be at least the highest `day` the document records;
earlier is `422 validation_failed`.

## A starting policy

The policy of §14 applies, with one change: an upgrade is added only when rule 3 allows it
to be added to the plan; the version it moves to is the oldest that closes the exposure and
that rule 3 allows. An exposure that no such version closes is passed over. When a walk adds an
upgrade, walk the list again. When a walk adds nothing, take the first exposure on the list
that a set of upgrades of its deployment, which rule 3 allows to be added to the plan
together, would close; add such a set with the fewest upgrades and walk again. Stop when
there is none.

LEDGER:
R1: Stage-1 (R1-R25) and stage-2 (R1-R19) requirements continue to apply with the changes below; stage-3/ starts as a copy of stage-2/; stage-2/ and earlier stages stay unchanged | source: "The stage-1 and stage-2 requirements continue to apply, with the changes below."
R2: Release may carry "requires": up to 10 entries {package, range}, same ecosystem, range as §3 in the ecosystem's order; package other than own, at most once per release, need not have a release; release record always shows requires ([] when none); invalid -> 422 | source: "A release may carry `"requires"`: a list of up to 10 requirements"
R3: A package requires another on a deployment when the release of the version it runs lists it; the requirement holds when the deployment runs the required package at a version inside the range | source: "The requirement **holds** when the deployment runs the required package at a version inside the requirement's range."
R4: Top-level = a package the deployment runs that no other package it runs requires; every exposure gains `via`: top-level packages (package names, package order, no repeats) from which the exposure's package is reached through requirements among run packages, including itself when top-level; empty when none reaches it | source: "Every exposure gains `via`"
R5: Plan rule 3 gains: after a deployment's upgrades in a plan are carried out together, every requirement of an upgraded package holds, and so does every requirement on an upgraded package; a deployment's upgrades on one day are carried out at the same time | source: "every requirement of an upgraded package holds, and so does every requirement on an upgraded package."
R6: Plan rule 4 replaced: fewer than `slots` slots only when no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure (sets of coordinated upgrades, e.g. clients plus library, must be found when slots allow) | source: "no set of upgrades of one deployment, which rule 3 allows to be added to the plan together, would close an open exposure."
R7: `as_of` query on GET /exposures and GET /summary: integer 0..highest accepted day else 422 (checked after limit and after); shows the fleet at the end of that day: exposures open then with version and via then; exploited = exploited_day <= as_of; overdue = as_of > fix_by; summary day = as_of, counts/risk from those exposures with weights on that day; other params still apply | source: "With `as_of`, the response shows the fleet as it stood at the end of that day"
R8: `as_of` on GET /deployments/{id}: same rule; criticality and windows as then, latest scan up to that day, its day as last_scan_day (null when none) | source: "shows the deployment as it stood at the end of that day"
R9: POST /_test/import also accepts a stage-2 export: releases require nothing, ecosystems kept, quarter continues, earlier completed responses repeated exactly; after such an import `as_of` below the highest day the document records is 422 | source: "`POST /_test/import` also accepts a document exported by the stage-2 service."
R10: Starting policy of §14 as changed is only a baseline | source: "add such a set with the fewest upgrades and walk again. Stop when there is none."
R11 (objective): plans minimise quarter loss beating the extended starting policy (policy-only scores 0) while obeying rule 3 requirements and slot rules | source: "a service that only does what the spec's starting policy says scores 0" (objective) measured by: C:/band-work/starfield-buildathon-2026/challenges/exposure/test/world_3.py (make_quarter, World, audit) and C:/band-work/starfield-buildathon-2026/challenges/exposure/test/held.py (quarter_score, score)
ASSUMPTION (R2): requires validation errors (bad range, own package, duplicate, more than 10, unknown field) are 422 validation_failed; the required package name follows the package name rule.
ASSUMPTION (R7/R9): historical views need per-day history of scans, changes, releases, advisories and exploited flags; the stage-2 dashboard is unchanged.

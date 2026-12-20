CARD: handoff
KIND: ready
SEAT: builder
TO: @justharsh2407/j-verifier, @justharsh2407/j-falsifier
STAGE: 3
REPO: C:/band-work/judged-result-2
CARDS: factory
COMMIT: 34b2d3041d1a9c4215388d87fe6906ed4871fb36
LEDGER: R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11
CLAIM: Stage 3 on stage-3/build, in three commits on bdc1f42 (4b1bb91, 0c81813, 34b2d30). stage-3/ is a copy of stage-2/, and stage-1/, stage-2/ and acceptance/ are unchanged (R1). The commits add:
- releases with validated `requires`, shown as [] when there are none (R2);
- `via` on every exposure, from the requirements among the packages a deployment runs (R3, R4);
- plans that keep every requirement of and on an upgraded package holding, with a deployment's upgrades carried out together (R5);
- an exact rule-4 fill over sets of upgrades of one deployment (R6);
- `as_of` on GET /exposures, /summary and /deployments/{id}, from a per-day history kept through restarts and exports (R7, R8);
- import of stage-2 exports (and stage-1 ones, through stage 2), with `as_of` refused below the import's day (R9);
- the stage-3 starting policy kept only as a baseline (`planner.baseline`, R10);
- a bundle planner that beats it on every quarter measured (R11).
COMMANDS:
- `git -c user.name=Builder -c user.email=builder@factory.invalid commit` on stage-3/build, three times (4b1bb91, 0c81813, 34b2d3041d1a9c4215388d87fe6906ed4871fb36) -> exit 0 each
- `git diff --exit-code --stat main 34b2d30 -- stage-1 stage-2 acceptance` (no difference) -> exit 0
- `git clone -q --branch stage-3/build --no-local C:/band-work/judged-result-2 C:/band-work/checks/b3-clone1` (HEAD 34b2d3041d1a9c4215388d87fe6906ed4871fb36) -> exit 0
- `cd stage-3 && python -m pytest -q -p no:cacheprovider` in the clone (349 passed) -> exit 0
- `docker build -q -t exposure-b3:34b2d30 .` in clone stage-3, `docker build -q -t exposure-b3-l2:34b2d30 ../stage-2`, `docker build -q -t exposure-b3-l1:34b2d30 ../stage-1` -> exit 0 each
- `docker run -d --name b3-svc --cpus 2 --memory 3g -e PORT=8080 -p 18101:8080 exposure-b3:34b2d30`, likewise `b3-obj` on 18102 and `b3-ui` on 18103; `b3-l1` (stage-1 image) on 18104 and `b3-l2` (stage-2 image) on 18105 -> exit 0 each
- `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:<port>/health` for 18101-18105 (200 each) -> exit 0
- `python .work/builder-checks/acceptance/stage-3/check.py http://127.0.0.1:18101 "docker restart --signal KILL b3-svc" http://127.0.0.1:18104 http://127.0.0.1:18105` (stage-3/verify f56e279; "Stage 3 HTTP checks passed") -> exit 0
- `PYTHONPATH="<challenge>/exposure/test;<starfield>" python .work/builder-checks/acceptance/stage-3/objective.py http://127.0.0.1:18102` (seeds 61-70; scores 21.9 68.6 38.6 46.3 46.0 43.9 39.9 39.1 13.5 40.7, mean 39.85; every quarter's loss below its start loss) -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc '~/harness-venv/bin/python /mnt/c/band-work/judged-result-2/.work/builder-checks/acceptance/stage-2/dashboard.py http://127.0.0.1:18103'` -> exit 0
- `EXPOSURE_URL=http://127.0.0.1:18103 python -m pytest -q -p no:cacheprovider tests/test_http.py` in clone stage-3 (3 passed; includes a kill restart with requirements and as_of reads) -> exit 0
- `python tools/http_quarter.py --world <challenge>/test --url http://127.0.0.1:18103 --seed 3 --stage 3 --restart-container b3-ui --restart-day 40` (world_3 over HTTP with a restart on day 40; loss 54899721, slowest answer 0.323 s) -> exit 0
- `python tools/simulate.py --world <challenge>/test --seeds 1-40 --jobs 12 --size small --audit` in the clone (mean 33.18; a rule-3/4 or audit failure raises and exits non-zero) -> exit 0
- `python tools/simulate.py --world <challenge>/test --seeds 1-12 --jobs 12 --profile staggered --audit` in the clone (mean 74.93) -> exit 0
- `docker rm -f b3-svc b3-obj b3-ui b3-l1 b3-l2` -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 && ~/harness-venv/bin/python -m harness run --track exposure --repo /mnt/c/band-work/checks/b3-clone1 --stage 3 --mode isolated --out /mnt/c/band-work/checks/b3-run1'` (revision 34b2d30, highest_contiguous 3: stage 1 8 passed, stage 2 12 passed, stage 3 6 passed; the stage 4 probe fails as expected) -> exit 0
- `python .work/builder-logs/s3/mutants3.py` (one mutation at a time on copies of .work/builder at 34b2d30; runs the unit tests): 15 of 16 DETECTED. `no-final-fill` SURVIVED (346 passed). See NOTE. -> exit 0
NOTE:
- Objective (R11): five approaches are logged in factory/stage-3/attempts.md; attempt 2 is kept. On world_3 seeds 1-12 at the default size it scores 65.27 / 72.26 / 74.93 (standard / shared / staggered). On held-out seeds 41-52 with --audit it scores 63.63 / 70.08 / 73.92, with lowest quarters 58.8 / 64.2 / 67.5 and all 36 audits passed. Those held-out runs and the fill probe below ran on the uncommitted working tree just before 0c81813, not on 34b2d30. I did not rerun them. The clean-clone simulate runs above are on 34b2d30, and their means (small 33.18, staggered 74.93) match attempt 2's logged figures exactly.
- `no-final-fill` is an equivalent mutant. The second rule-4 fill runs after proactive upgrades and free joins. Those steps only add moves, and every group they open takes a slot, so a closing set that fits after them, joined with them, already fitted in the first exact fill. A probe counted the second fill's additions over 2,025 plans in 45 small quarters: 0 (`.work/builder-logs/s3/fillprobe.py`, `fillprobe-small.txt`).
- Speed: the slowest request measured alone is a plan, 0.275 s, on held-out seed 44 staggered (`prof-held44.txt`). The simulator's `slowest` column reads up to 1.66 s when 12 quarters run at once on 16 cores without `quiet_collector`; the served app (`app/main.py`) turns off full garbage-collector passes.
- History (R7/R8/R9): every deployment and open exposure keeps per-day records from day 0, or from the import day after a stage-1 or stage-2 import; `as_of` below that floor or above the current day is 422, checked after `limit` and `after`.
FILES:
- factory/stage-3/03-handoff-builder.md (this whole card, TASK and LEDGER included)
- factory/stage-3/attempts.md
- C:/band-work/checks/b3-run1/report.json
- C:/band-work/judged-result-2/.work/builder-logs/s3/ev/ (summary.txt and one log per command above), and s3/ (held-*.txt, a*-*.txt, mutants3.py, fillprobe.py)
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

NOTE: stage-3.md says the stage-1 and stage-2 requirements continue to apply; their full texts are in C:/band-work/judged-result-2/factory/stage-1/TASK.md (section "STAGE 1 REQUIREMENTS") and C:/band-work/judged-result-2/factory/stage-2/TASK.md (section "STAGE 2 REQUIREMENTS"). Named sections such as "Versions" refer to stage-2.md.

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

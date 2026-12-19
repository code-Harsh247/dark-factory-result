CARD: handoff
KIND: ready
SEAT: builder
TO: @justharsh2407/j-verifier, @justharsh2407/j-falsifier
STAGE: 1
REPO: C:/band-work/judged-result-2
CARDS: factory
COMMIT: 380a867dad372985585aeeed687d2cb7c08f9e42
LEDGER: R1, R2, R3, R4, R5, R6, R7, R8, R9, R10, R11, R12, R13, R14, R15, R16, R17, R18, R19, R20, R21, R22, R23, R24, R25
CLAIM: Round 1 rework of 0851056 (service code unchanged, tests only): stage-1/tests/test_api.py now detects every falsifier finding - R6 64-character ids accepted and 65 refused; R7 bare NaN/Infinity bodies refused; R8 reset criticality 0/6, empty or out-of-range windows refused; R12 10 ranges accepted and 11 refused; R5/R18 exposures open through any range, not only the first; R19 has_more exact at limit and limit+1; R20 a one-slot plan takes the only closing upgrade plus an independent rule 3/4 check of plans on 12 random fleets - and also the falsifier's two notes (baseline policy, spare-slot upgrades); the self-started HTTP test's timing bound is loosened (the container bound is unchanged).
COMMANDS:
- `git clone --branch stage-1/build C:/band-work/judged-result-2 C:/band-work/checks/builder-clone-3` (HEAD 380a867dad372985585aeeed687d2cb7c08f9e42) -> exit 0
- `docker build -t exposure-s1-builder stage-1` -> exit 0
- `docker run -d --name exposure-s1-b --cpus 2 --memory 3g -e PORT=8080 -p 127.0.0.1:18080:8080 exposure-s1-builder` -> exit 0
- `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:18080/health` (200) -> exit 0
- `cd stage-1 && python -m pytest -q tests` (68 passed) -> exit 0
- `cd stage-1 && EXPOSURE_URL=http://127.0.0.1:18080 python -m pytest -q tests/test_http.py` (1 passed, against the container) -> exit 0
- `python acceptance/stage-1/check.py http://127.0.0.1:18080 "docker restart --signal KILL exposure-s1-b"` (stage-1/verify aab3cf0713203a20cdf042a86e701f0319fa2040) -> exit 0
- `cd stage-1 && python tools/http_quarter.py --world C:/band-work/starfield-buildathon-2026/challenges/exposure/test --url http://127.0.0.1:18080 --seed 11 --restart-container exposure-s1-b --restart-day 40` (audit passed, loss 38007131, slowest 0.054 s) -> exit 0
- `docker run -d --name exposure-s1-bobj --cpus 2 --memory 3g -e PORT=8080 -p 127.0.0.1:18081:8080 exposure-s1-builder` -> exit 0
- `PYTHONPATH=C:/band-work/starfield-buildathon-2026/challenges/exposure/test python acceptance/stage-1/objective.py http://127.0.0.1:18081` (stage-1/verify aab3cf0) -> exit 0
- `cd stage-1 && python tools/simulate.py --world C:/band-work/starfield-buildathon-2026/challenges/exposure/test --seeds 21-30 --audit` (mean score 51.86) -> exit 0
- `python .work/builder-logs/mutants.py C:/band-work/checks/builder-clone-3/stage-1` (all 10 falsify.py mutants, the 8 findings plus the 2 notes, fail stage-1/tests/test_api.py) -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 && ~/harness-venv/bin/python -m harness run --track exposure --repo /mnt/c/band-work/checks/builder-clone-3 --stage 1 --mode isolated --out /mnt/c/band-work/checks/builder-run-3'` (stage 1 pass, 8/8) -> exit 0
FILES:
- C:/band-work/judged-result-2/.work/builder-logs/mutants-3.txt
- C:/band-work/judged-result-2/.work/builder-logs/mutants.py
- C:/band-work/checks/builder-run-3/report.json
- factory/stage-1/attempts.md
TASK:
Build stage 1 of this service. This message is the only human input: ask nobody anything.

Result repository (absolute path): C:/band-work/judged-result-2
Card folder, inside that repository: factory
Commit to start from: 711b9557bd444dac20beb39bfed18983c51b504f
Deliverable folder: stage-1/, holding source, a Dockerfile and RUN.md.
Team: @justharsh2407/j-builder, @justharsh2407/j-verifier, @justharsh2407/j-falsifier. Add them to this room before the first handoff.

Checking tool (the verifier runs it, in this strictest mode, from Git Bash on this machine):
MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 &amp;&amp; ~/harness-venv/bin/python -m harness run --track exposure --repo &lt;clean clone as a /mnt/c/... path> --stage 1 --mode isolated --out /mnt/c/band-work/checks/&lt;new name>'

Stage 1 requirements are in the file /c/band-work/starfield-buildathon-2026/challenges/exposure/spec/stage-1.md. Read the whole file and follow it in full.

Objective and measuring code: the service is scored by simulated quarters, and a service that only does what the spec's starting policy says scores 0. The simulator that plays a quarter against a running service is /c/band-work/starfield-buildathon-2026/challenges/exposure/test/world_1.py (make_quarter, World, audit), and /c/band-work/starfield-buildathon-2026/challenges/exposure/test/held.py turns a quarter's loss into a score. Treat the score as the stated objective with these files as its measuring code, as your mandates describe. Open these files when the stage starts.

----- STAGE 1 REQUIREMENTS (full text of /c/band-work/starfield-buildathon-2026/challenges/exposure/spec/stage-1.md) -----

# Exposure — Stage 1: what runs, what is exposed, what to patch

This stage defines the initial service and its API.

Work from the requirements in this document. Source code, API documentation and schemas from
existing products in this domain must not be used.

## 1. Scope

Exposure is the backend that tracks which software an organization's deployments run, which
published advisories that software is exposed to, and which upgrades to make each day with
the maintenance time available. Only the HTTP API is required.

The service does not run the fleet. A security feed publishes releases and advisories, a
scanner reports what each deployment runs, and operations asks each day for a patch plan.
Which upgrades go on the plan is the service's decision.

The following apply to all operations, including concurrent requests and retries:

1. What a deployment runs is what its latest scan reported. Nothing else changes it.
2. A deployment is exposed to an advisory exactly while it runs the advisory's package at a
   version inside one of the advisory's ranges.
3. A plan upgrades only deployments whose windows include the plan's day, only packages the
   deployment runs, and only to a released version newer than the one it runs. It makes at
   most `slots` upgrades and at most one per deployment and package.
4. A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would
   close an open exposure.
5. An exposure's fix-by day is set when the exposure opens and never changes.

Days are integers and all arithmetic is exact. Vulnerability scanning, exploit detection,
installing software and notifying people are out of scope. Teams and deployments all exist
before they can be referenced.

## 2. Delivery and deployment

Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and
starts the service without manual setup. Language, framework and storage are unrestricted.

The submitted `Dockerfile` is built, the resulting image is started with `-e PORT=<port>`
and a port mapping, and only its HTTP behaviour is exercised. Runtime networking has no
outbound access.

### Resource limits

| Limit | Value |
|---|---|
| CPU | 2 vCPU |
| Memory | 3 GiB |
| Start to first healthy response | 60 s |
| Concurrent requests | up to 50 in flight |
| Data volume | up to 20 teams, 300 deployments, 100 packages, 3,000 releases, 600 advisories, 30 packages per deployment and 180 days |
| Per-request timeout | 1 s (10 s for `POST /_test/reset` and `POST /_test/import`) |
| Outbound network | available during `docker build`, **none at run time** |
| Disk | kept across a restart of the container |

State survives a restart of the container, including one that gives the process no chance to
shut down: every response the service has sent stays true after it.

## 3. Days and versions

**Days.** Every request that changes state carries `day`, an integer 0 or more. The service
takes the day from the request and never from its own clock. A request whose `day` is lower
than the highest `day` the service has accepted is refused with `409 stale_time`, changing
nothing. The highest accepted `day` rises only with a `200` or `201` response. A day `d` is
in a deployment's windows when `d mod 7` is one of its `windows`.

**Versions.** A version is `MAJOR.MINOR.PATCH`: three non-negative integers of at most 9
digits each, separated by dots, with no leading zero (`0` itself is allowed) and nothing
else. Versions compare component by component, as numbers: `1.10.0` is newer than `1.9.0`.
Any other text where a version is expected is `422 validation_failed`.

**Ranges.** A range is `{"introduced": <version or null>, "fixed": <version or null>}`. A
version `v` is inside it when `introduced` is null or `v` is at least `introduced`, and
`fixed` is null or `v` is older than `fixed`. When both are versions, `introduced` is older
than `fixed`.

**Names.** A package name matches `^[a-z0-9][a-z0-9-]{0,63}$`. Ids (`team_id`,
`deployment_id`, `advisory_id`) match `^[A-Za-z0-9_.:-]{1,64}$`. Wherever names or ids
give an order, they compare as strings, character by character.

## 4. Runtime contract

- `GET /health` returns `200` once the service is ready.
- Errors are `{"error": {"code": "<code>", "message": "<text>"}}` with the status given in
  this document. A malformed body, a missing field, a wrong type or a value out of range is
  `422 validation_failed`. A request body, or an object inside it, with a field that is not
  named for it is `422 validation_failed`. An unknown id in a path is `404 not_found`.
- A request is checked in this order, and the first failure is the response: the token, what
  the caller may do, the ids in the path, the body, a repeated key (§12), `stale_time` (§3),
  then the state the request needs.
- `POST /_test/reset` replaces all state with the body below and returns `204`. An invalid
  body is `422 validation_failed` and changes nothing.

```json
{
  "teams":       [{"team_id": "t1", "token": "..."}],
  "deployments": [{"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]}],
  "feed_token": "...", "scanner_token": "...", "ops_token": "..."
}
```

Ids and tokens are unique non-empty strings. `criticality` is an integer from 1 to 5.
`windows` is a non-empty list of distinct integers from 0 to 6. Every deployment's `team_id`
is a listed team. After a reset the highest accepted `day` is 0 and there are no releases,
advisories, scans or plans.

## 5. Callers

Every endpoint except `/health` and the `/_test/` endpoints requires
`Authorization: Bearer <token>`. A missing or unknown token is `401 unauthenticated`. A token
that is known but not allowed to make the call is `403 forbidden`.

| Caller | May |
|---|---|
| feed | publish releases and advisories; flag an advisory exploited |
| scanner | report scans |
| team | read its own deployments and their exposures |
| ops | ask for plans; change deployments; give new tokens; read every deployment, exposure and advisory, and the summary |

Another team's deployment is `404 not_found` to a team, not `403`.

```
POST /tokens      ops
{"team_id": "t1", "token": "...", "day": 12}
→ 200 {"token": {"team_id": "t1", "day": 12}}
```

Ops gives the feed, the scanner or a team a new token. The body names exactly one of `role`,
`feed` or `scanner`, and `team_id`; anything else is `422 validation_failed`. An unknown
team is `404 not_found`. A token that any caller holds or has held is `409 token_taken`.
From then on the caller's old token is unknown and the new one acts as that caller. The
answer does not repeat the token.

## 6. Releases

```
POST /releases        feed
{"package": "libz", "version": "1.2.0", "day": 0}
→ 201 {"release": {"package": "libz", "version": "1.2.0", "day": 0}}
```

A package exists once it has a release. Releasing a package and version that are already
released is `409 already_released`.

## 7. Advisories

```
POST /advisories      feed
{"advisory_id": "A1", "package": "libz",
 "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
 "severity": 75, "likelihood": 120, "day": 3}
```

`ranges` holds 1 to 10 ranges. `severity` is an integer from 0 to 100 and `likelihood` an
integer from 0 to 1,000 (per mille). The package need not have a release yet. A known
`advisory_id` is `409 already_exists`. Accepted: `201` with

```json
{"advisory": {"advisory_id": "A1", "package": "libz",
              "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}],
              "severity": 75, "likelihood": 120,
              "published_day": 3, "exploited_day": null}}
```

```
POST /advisories/{advisory_id}/exploited      feed
{"day": 9}
→ 200 {"advisory": {..., "exploited_day": 9}}
```

An advisory already flagged is `409 already_exploited`. `GET /advisories/{advisory_id}`
(ops) returns `{"advisory": {...}}`.

## 8. Deployments and scans

```
POST /deployments/{deployment_id}/scans      scanner
{"day": 4, "packages": [{"package": "libz", "version": "1.0.0"}]}
→ 200 {"deployment": {...}}
```

The list replaces everything the deployment runs; an empty list means it runs nothing. A
package listed twice is `422 validation_failed`. A package and version that have not been
released is `409 unknown_release`.

```
GET /deployments/{deployment_id}       team (own), ops
{"deployment": {"deployment_id": "d1", "team_id": "t1", "criticality": 3,
                "windows": [0, 3],
                "packages": [{"package": "libz", "version": "1.0.0"}],
                "last_scan_day": 4}}
```

`packages` is in package order. `last_scan_day` is `null` before the first scan.

```
POST /deployments/{deployment_id}/changes      ops
{"day": 20, "criticality": 5, "windows": [1, 4]}
→ 200 {"deployment": {...}}
```

A change carries `day` and at least one of `criticality` and `windows`, each as in §4. From
the change's `day` on, the deployment has the new values: its record, its weights (§11) and
the plans asked for after the change (§10) use them. A change does not move the fix-by day
of an exposure already open.

The scanner reports a deployment on the first day it sees a change in what it runs. What
runs changes when a team carries out an upgrade from a plan, and when a team deploys on its
own.

## 9. Exposures

An exposure is one deployment exposed to one advisory (§1, rule 2). It opens on the day
rule 2 starts to hold, through a scan or through the advisory's publication, and closes on
the day it stops holding. An exposure that closes and later holds again is a new exposure.

```json
{"deployment_id": "d1", "advisory_id": "A1", "package": "libz", "version": "1.0.0",
 "opened_day": 4, "fix_by": 34, "exploited": false, "overdue": false}
```

- `version` is the version the deployment runs.
- `fix_by = opened_day + 7` for `severity` 90 or more, `+ 30` for 70 to 89, `+ 90` for 40 to
  69 and `+ 180` below 40.
- `exploited` is true once the advisory has an `exploited_day`.
- `overdue` is true when the highest accepted `day` is greater than `fix_by`.

`GET /exposures` returns `{"exposures": [...], "has_more": bool}`: the open exposures in
`deployment_id` order, then `advisory_id`. A team sees only its own deployments' exposures;
ops sees all. Optional query parameters: `deployment_id` (only that deployment's), `limit`
(1 to 500, default 100) and `after` (`<deployment_id>/<advisory_id>`: the list continues
with the exposures that sort after it). A `deployment_id` that is unknown, or is another
team's to a team, is `404 not_found`. A `limit` outside its range or an `after` that is not
two ids joined by `/` is `422 validation_failed`.

## 10. Plans

```
POST /plans           ops
{"day": 7, "slots": 12}
→ 201 {"plan": {"day": 7, "slots": 12,
                "upgrades": [{"deployment_id": "d1", "package": "libz", "version": "1.2.0"}]}}
```

`slots` is an integer from 0 to 1,000. The plan follows rules 3 and 4 of §1. There is one
plan per day: asking for a plan for a day that already has one is `409 already_planned`.

An upgrade closes an exposure when the advisory's ranges do not contain the upgrade's
version. A plan changes nothing a deployment runs (§1, rule 1). Each deployment's team
carries out the plan's upgrades for it on the plan's day, and the scanner reports the
result (§8).

## 11. Risk and the quarter's loss

An open exposure's **weight** on day `d` is

```
weight = criticality × severity × (10 if the advisory's exploited_day ≤ d else 1)
                                × (5 if d > fix_by else 1)
```

with the criticality the deployment has on day `d` (§8).

`GET /summary` (ops) returns the fleet as of the highest accepted `day`:

```json
{"day": 41, "open_exposures": 212, "overdue": 9, "exploited_open": 14, "risk": 187400}
```

`exploited_open` counts open exposures whose `exploited` is true. `risk` is the sum of the
weights of the open exposures on that day.

A quarter's **loss** is the sum, over its days, of the weights of the exposures that hold
once that day's plan has been carried out.

## 12. Retries

`POST /releases`, `POST /advisories`, `POST /advisories/{id}/exploited`,
`POST /deployments/{id}/scans`, `POST /deployments/{id}/changes`, `POST /tokens` and
`POST /plans` require an `Idempotency-Key` header of 1 to 200 characters; a missing or
invalid one is `422 validation_failed`.

Keys are scoped to the caller, not to its token: a caller keeps its keys when it gets a new
token. Repeating a request with the same key and the same body returns the first response
again, status and body, and changes nothing: no second release, advisory, scan, change or
plan. That includes a first response that was a refusal. The same key with a different body
or on a different path is `409 idempotency_key_reuse`. A repeat is recognised before the
`stale_time` check, so a retry of an earlier request still returns its response.

A repeat is recognised after a restart of the container (§2).

## 13. State transfer

`GET /_test/export` returns a JSON document from which `POST /_test/import` restores the
service: the teams, deployments and tokens of the reset, every release, advisory, scan,
change, new token, exposure and plan, the highest accepted `day`, and the completed
responses of §12. A successful import returns `204`. After an import, the service behaves as
the exporting one would have. The format of the document is the service's own. An import of
a document the service did not produce is `422 validation_failed` and changes nothing.

## 14. A starting policy

The following policy satisfies this document. It is a starting point, not a requirement.

> For a plan, list each open exposure on a deployment whose windows include the plan's day
> and which some released version newer than the one the deployment runs would close. Rank
> them by weight on that day, highest first; on a tie, the lower `deployment_id`, then the
> lower `advisory_id`. Take them in order: if the plan has no upgrade yet for that
> deployment and package, add one to the oldest released version newer than the one the
> deployment runs that lies outside every range of that advisory. Stop when the plan has
> `slots` upgrades or the list ends.

How well a quarter went is its loss (§11). A service that plans better than this policy ends
the same quarter with a lower one.

LEDGER (full; identical text in factory/stage-1/LEDGER.md):
R1: Deliver HTTP service in stage-1/ with Dockerfile and RUN.md; image started with -e PORT=<port>; builds/starts with no manual setup; no runtime outbound network; GET /health 200 within 60 s | source: "Deliver an HTTP service, a `Dockerfile` and a `RUN.md` with a command that builds and starts the service without manual setup."
R2: Resource/volume limits: 2 vCPU, 3 GiB, 50 concurrent requests, per-request 1 s (10 s for /_test/reset and /_test/import), data up to stated volumes | source: "Per-request timeout | 1 s (10 s for `POST /_test/reset` and `POST /_test/import`)"
R3: Durability: state, incl. idempotency records, persists across restart/kill; every sent response stays true | source: "every response the service has sent stays true after it."
R4: Days: state-changing requests carry integer day >= 0; day from request only; day lower than highest accepted -> 409 stale_time, no change; highest day rises only with 200/201; window membership d mod 7 | source: "is refused with `409 stale_time`, changing nothing."
R5: Versions strict MAJOR.MINOR.PATCH (<=9 digits, no leading zero), numeric comparison; else 422 validation_failed; ranges {introduced,fixed} semantics, introduced<fixed when both versions | source: "Any other text where a version is expected is `422 validation_failed`."
R6: Names/ids regexes; string ordering char by char | source: "they compare as strings, character by character."
R7: Error format {"error":{code,message}}; 422 for malformed/missing/wrong type/out of range/unknown fields (body and nested objects); 404 unknown path id; check order token, permission, path ids, body, repeated key, stale_time, state | source: "A request is checked in this order, and the first failure is the response"
R8: POST /_test/reset replaces all state, 204; invalid body 422 no change; validation of ids/tokens uniqueness, criticality 1-5, windows, team refs; day 0 after reset | source: "`POST /_test/reset` replaces all state with the body below and returns `204`."
R9: Auth: Bearer tokens; missing/unknown 401 unauthenticated; known but not allowed 403 forbidden; caller permissions table; other team's deployment is 404 to a team | source: "Another team's deployment is `404 not_found` to a team, not `403`."
R10: POST /tokens (ops): exactly one of role/feed/scanner plus team_id, 200 {"token":{team_id,day}}, unknown team 404, token held or ever held 409 token_taken, old token becomes unknown | source: "A token that any caller holds or has held is `409 token_taken`."
R11: POST /releases (feed): 201 {"release":...}; duplicate package+version 409 already_released | source: "Releasing a package and version that are already released is `409 already_released`."
R12: POST /advisories (feed): 1-10 ranges, severity 0-100, likelihood 0-1000, 201 advisory with published_day and exploited_day null; known id 409 already_exists; package need not have release; opens exposures on publication | source: "A known `advisory_id` is `409 already_exists`."
R13: POST /advisories/{id}/exploited (feed) 200, 409 already_exploited; GET /advisories/{id} (ops) | source: "An advisory already flagged is `409 already_exploited`."
R14: POST /deployments/{id}/scans (scanner): list replaces everything run; empty allowed; duplicate package 422; unreleased package+version 409 unknown_release; 200 {"deployment"}; packages in package order; last_scan_day null before first scan | source: "A package and version that have not been released is `409 unknown_release`."
R15: GET /deployments/{id} (team own, ops) shape | source: "`packages` is in package order. `last_scan_day` is `null` before the first scan."
R16: POST /deployments/{id}/changes (ops): day plus at least one of criticality/windows; new values apply from change day on (record, weights, plans); does not move open fix_by | source: "A change does not move the fix-by day of an exposure already open."
R17: Rule 1: deployment runs exactly what its latest scan reported; nothing else changes it (plans do not change it) | source: "What a deployment runs is what its latest scan reported. Nothing else changes it."
R18: Rule 2/exposures: exposed exactly while running advisory package at a version inside a range; opens on scan or advisory publication; closes when it stops holding; reopened is new exposure; fix_by set at open, never changes; fix_by = opened_day + 7/30/90/180 by severity >=90 /70-89 /40-69 /<40; exploited; overdue when highest day > fix_by | source: "An exposure that closes and later holds again is a new exposure."
R19: GET /exposures: open exposures ordered deployment_id then advisory_id; team sees own, ops all; query deployment_id (404 if unknown/other team's), limit 1-500 default 100, after "<deployment_id>/<advisory_id>"; invalid -> 422; {"exposures","has_more"} | source: "A `limit` outside its range or an `after` that is not two ids joined by `/` is `422 validation_failed`."
R20: POST /plans (ops): slots 0-1000, 201 plan with upgrades; one plan per day else 409 already_planned; rule 3 (windows include plan day, only packages run, only released newer version, <= slots, <=1 per deployment+package); rule 4 (fewer than slots only if no further allowed upgrade would close an open exposure); upgrade closes exposure when advisory ranges do not contain upgrade version | source: "A plan makes fewer than `slots` upgrades only when no further upgrade allowed by 3 would close an open exposure."
R21: Weight = criticality x severity x (10 if exploited_day <= d) x (5 if d > fix_by), criticality as of day d; GET /summary (ops) {day, open_exposures, overdue, exploited_open, risk} as of highest accepted day | source: "`risk` is the sum of the weights of the open exposures on that day."
R22: Idempotency-Key (1-200 chars) required on releases, advisories, exploited, scans, changes, tokens, plans, else 422; same key+body replays first response (including refusals) with no change; same key different body/path -> 409 idempotency_key_reuse; scoped to caller not token; recognised before stale_time; survives restart | source: "The same key with a different body or on a different path is `409 idempotency_key_reuse`."
R23: GET /_test/export and POST /_test/import: round-trip full state incl. idempotency responses, tokens, day; 204; foreign document 422 and no change; behaves as exporter would | source: "After an import, the service behaves as the exporting one would have."
R24: Exact integer arithmetic for days/weights; concurrent requests and retries stay correct | source: "Days are integers and all arithmetic is exact."
R25 (objective): Plan choice minimises quarter loss: score is zero for the starting policy and rises as loss falls below it; the service's plans should beat the section-14 policy (e.g. prefer upgrades closing the greatest total weight, choosing versions that close the most exposures on that package, using slots fully on highest-value upgrades, accounting for deployments' windows/future days) while obeying rules 3 and 4 | source: "How well a quarter went is its loss (§11). A service that plans better than this policy ends the same quarter with a lower one." (objective) measured by: /c/band-work/starfield-buildathon-2026/challenges/exposure/test/world_1.py (make_quarter, World, audit) and /c/band-work/starfield-buildathon-2026/challenges/exposure/test/held.py (quarter_score, score)
ASSUMPTION (R25): the starting policy of §14 is only a baseline; any plan satisfying rules 3 and 4 is valid, and the builder must read world_1.py/held.py to learn how a quarter is played and audited.
ASSUMPTION (R7/R22): where §4 check order and §12 interact, follow the stated order literally; an Idempotency-Key replay is checked before stale_time.

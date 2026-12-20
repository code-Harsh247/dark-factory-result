CARD: handoff
KIND: ready
SEAT: builder
TO: @justharsh2407/j-verifier, @justharsh2407/j-falsifier
STAGE: 2
REPO: C:/band-work/judged-result-2
CARDS: factory
COMMIT: 61932e92173a654ed87d0ff61760187bb27d37ea
LEDGER: R1, R5 (fix); the claims for R1-R19 at b7b7a7e and 35cf0e5 otherwise stand unchanged
CLAIM: One commit on 35cf0e5 that addresses the one finding of factory/stage-2/09-verdict-falsifier.md, coerce-float-version (R1/R5): a new test, test_a_version_that_is_not_a_string_is_422, sends JSON numbers (1.5, 2.0, 0.5, 1e3, 1, 0), booleans, lists, objects and null as the version of a release, a yank and a scan entry, and the numbers, booleans, lists and objects as either bound of an advisory range. It runs for each of the four ecosystems and requires 422 validation_failed every time. It also requires that nothing refused is kept, and that the texts "1.5" and "2.0" still release with 201 in heron and crane. So a mutant that turns 1.5 into "1.5" fails it. Service code and every other file are unchanged from 35cf0e5 (diff: stage-2/tests/test_stage2.py, +29 lines); the earlier fixes all stay.
COMMANDS:
- `git -c user.name=Builder -c user.email=builder@factory.invalid commit` on stage-2/build (61932e92173a654ed87d0ff61760187bb27d37ea) -> exit 0
- `git diff --exit-code e9a62b1 61932e9 -- stage-1` (stage-1/ unchanged) -> exit 0
- `git diff --stat 35cf0e5 61932e9` (stage-2/tests/test_stage2.py | 29 +) -> exit 0
- `git clone -q --branch stage-2/build --no-local C:/band-work/judged-result-2 C:/band-work/checks/b2-clone5` (HEAD 61932e92173a654ed87d0ff61760187bb27d37ea) -> exit 0
- `cd stage-2 && python -m pytest -q -p no:cacheprovider` in the clone (181 passed) -> exit 0
- `docker build -q -t exposure-b2:61932e9 .` in clone stage-2 -> exit 0
- `docker build -q -t exposure-b2-legacy:61932e9 ../stage-1` -> exit 0
- `docker run -d --name b2-svc --cpus 2 --memory 3g -e PORT=8080 -p 18091:8080 exposure-b2:61932e9`, likewise `b2-obj` on 18092, `b2-ui` on 18093, and `b2-legacy` (stage-1 image) on 18094 -> exit 0 each
- `curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:18091/health` (200) -> exit 0
- `python .work/builder-checks/acceptance/stage-2/check.py http://127.0.0.1:18091 "docker restart --signal KILL b2-svc" http://127.0.0.1:18094` (stage-2/verify 66466c3; "Stage 2 HTTP checks passed") -> exit 0
- `PYTHONPATH="<challenge>/exposure/test;<starfield>" python .work/builder-checks/acceptance/stage-2/objective.py http://127.0.0.1:18092` (10 quarters, scores 12.6 15.3 19.6 36.7 32.6 27.7 21.2 37.7 36.9 16.4, mean 25.67) -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc '~/harness-venv/bin/python /mnt/c/band-work/judged-result-2/.work/builder-checks/acceptance/stage-2/dashboard.py http://127.0.0.1:18093'` -> exit 0
- `curl -X POST -H "Authorization: Bearer feed" -H "Idempotency-Key: r2-float" -d '{"ecosystem":"heron","package":"sample","version":1.5,"day":0}' http://127.0.0.1:18091/releases` (422 validation_failed) -> exit 0
- `python .work/builder-logs/s2/mutants2.py` (applies the round-1 mutants and falsify.py's coerce-float-version string verbatim, plus a broader coerce-number-version that also turns ints into text, to copies of .work/builder at 61932e9; runs tests/test_api.py and tests/test_stage2.py): all seven DETECTED. crane-case 2 failures, drop-old-refusals 1, drop-old-closed 1, dashboard-ignore-wren 1, bad-version-type 14, coerce-float-version 2, coerce-number-version 4 -> exit 0
- `cd stage-2 && python tools/simulate.py --world <challenge>/test --seeds 1-40 --jobs 12 --audit` in the clone (mean 62.09; an audit violation would raise and exit non-zero) -> exit 0
- `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 && ~/harness-venv/bin/python -m harness run --track exposure --repo /mnt/c/band-work/checks/b2-clone5 --stage 2 --mode isolated --out /mnt/c/band-work/checks/b2-run5'` (revision 61932e9, highest_contiguous 2: stage 1 8 passed, stage 2 12 passed; the stage 3 probe fails as expected) -> exit 0
- `docker rm -f b2-svc b2-obj b2-ui b2-legacy` -> exit 0
NOTE: I did not run factory/stage-2/falsify.py itself; it works on the falsifier's own worktree copies. mutants2.py applies the same mutation strings to this commit's files. This round I did not rerun the container HTTP tests (tests/test_http.py with EXPOSURE_URL); the service code is the same as at 35cf0e5.
FILES:
- factory/stage-2/12-handoff-builder.md (this whole card, TASK and LEDGER included)
- C:/band-work/checks/b2-run5/report.json
- C:/band-work/judged-result-2/.work/builder-logs/s2/ (r2-*.txt for this commit, mutants2.py)
TASK:
Build stage 2 of this service. This message is the only human input: ask nobody anything.

Result repository (absolute path): C:/band-work/judged-result-2
Card folder, inside that repository: factory
Commit to start from: e9a62b1ae06bccc7ad775f4023886c12bfd9811e (stage 1 is accepted there)
Deliverable folder: stage-2/, holding source, a Dockerfile and RUN.md. Start it as a copy of stage-1/ and extend the copy; leave stage-1/ and every earlier stage unchanged.
Team: @justharsh2407/j-builder, @justharsh2407/j-verifier, @justharsh2407/j-falsifier (already in this room).

Checking tool (the verifier runs it, in this strictest mode, from Git Bash on this machine):
MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash -lc 'cd /mnt/c/band-work/starfield-buildathon-2026 &amp;&amp; ~/harness-venv/bin/python -m harness run --track exposure --repo &lt;clean clone as a /mnt/c/... path> --stage 2 --mode isolated --out /mnt/c/band-work/checks/&lt;new name>'

Stage 2 requirements are in the file /c/band-work/starfield-buildathon-2026/challenges/exposure/spec/stage-2.md. Read the whole file and follow it in full.

Objective and measuring code: the service is scored by simulated quarters, and a service that only does what the spec's starting policy says scores 0. The simulator that plays a quarter against a running service is /c/band-work/starfield-buildathon-2026/challenges/exposure/test/world_2.py (make_quarter, World, audit), and /c/band-work/starfield-buildathon-2026/challenges/exposure/test/held.py turns a quarter's loss into a score. Treat the score as the stated objective with these files as its measuring code, as your mandates describe. Open these files when the stage starts.

NOTE: stage-2.md says the stage-1 requirements continue to apply; their full text is in C:/band-work/judged-result-2/factory/stage-1/TASK.md (section "STAGE 1 REQUIREMENTS", numbered sections §1-§14 are the ones stage 2 refers to).

----- STAGE 2 REQUIREMENTS (full text of /c/band-work/starfield-buildathon-2026/challenges/exposure/spec/stage-2.md) -----

# Exposure — Stage 2: ecosystems and the dashboard

The stage-1 requirements continue to apply, with the changes below. Numbered section
references such as §3 and §9 refer to `stage-1.md`.

This stage has six parts. Packages now come from several ecosystems, each with its own way
of writing and ordering versions. Upgrades of one package to one version share a slot. The
feed can yank a release, and a deployment can be frozen. The service can take over the state
of a stage-1 service. And operations gets a dashboard in the browser.

## Ecosystems

Every package belongs to an **ecosystem**: `plain`, `wren`, `heron` or `crane`. A package is
its ecosystem and its name together: `libz` in `wren` and `libz` in `crane` are two packages,
each with its own releases and advisories. A deployment may run both.

A release, an advisory and each entry of a scan's `packages` may carry `"ecosystem"`. Without
it, the package is in `plain`. Any other value is `422 validation_failed`. Wherever §1-§14
speak of a package, they mean a package in its ecosystem.

Every record that names a package carries its ecosystem beside it:

```json
{"release": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 0}}
{"advisory": {"advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}}
{"deployment": {..., "packages": [{"ecosystem": "heron", "package": "libz", "version": "1.9"}]}}
{"deployment_id": "d1", "advisory_id": "A1", "ecosystem": "heron", "package": "libz", ...}
{"plan": {..., "upgrades": [{"deployment_id": "d1", "ecosystem": "heron", "package": "libz",
                             "version": "2.0"}]}}
```

A deployment's `packages` are in order of ecosystem name, then package name, each compared
as a string (§3).

`GET /exposures` takes one more optional query parameter, `ecosystem`: only the exposures of
packages in that ecosystem. Any other value is `422 validation_failed`.

## Versions

Each ecosystem has its own version text and its own order, below. Where a version is
expected (a release, a range, a scan), text that is not a version of the package's
ecosystem, or is longer than 64 characters, is `422 validation_failed`. A range's bounds are
in its advisory's ecosystem.

Two versions are **the same version** when neither is older than the other, even when they
are written differently. Every rule that compares versions uses this order, and every rule
about a released version means the same version, not the same text.

Records keep a version as the request that gave it wrote it: a release as released, ranges
as published, a deployment's `packages` and an exposure's `version` as the latest scan wrote
them, and an upgrade as the plan wrote it.

Below, a **number** is a non-negative integer written in decimal with at most 9 digits and no
leading zero (`0` itself is allowed). Strings compare character by character as in §3.

### plain

As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots, compared component by
component.

### wren

`MAJOR.MINOR.PATCH`, optionally followed by `-` and a pre-release, optionally followed by `+`
and build metadata: `1.4.0`, `1.4.0-rc.2`, `1.4.0+exp.7`, `1.4.0-rc.2+exp.7`.

- `MAJOR`, `MINOR` and `PATCH` are numbers.
- A pre-release and build metadata are each one or more identifiers separated by dots. An
  identifier is one or more of the characters `0-9`, `A-Z`, `a-z` and `-`.
- A pre-release identifier made only of digits is numeric and must be a number. Any other
  identifier is alphanumeric.

Two `wren` versions compare by these rules, in order:

1. `MAJOR.MINOR.PATCH`, as in `plain`.
2. A version without a pre-release is newer than one with a pre-release.
3. Two pre-releases compare identifier by identifier from the left, at the first pair that
   differs: two numeric identifiers as numbers, two alphanumeric identifiers as strings, and
   a numeric identifier is newer than an alphanumeric one. A pre-release whose identifiers
   are all equal to the first identifiers of a longer one is older than it.
4. Build metadata is ignored.

### heron

An optional epoch and `!`, then a release, then at most one suffix: `2.0`, `1.4.2`, `1!0.3`,
`2.0rc1`, `2.0.post3`, `3.1.dev0`.

- The epoch is a number. A version without one has epoch 0.
- The release is one to five numbers separated by dots.
- The suffix is one of `a`, `b` or `rc` followed by a number, or `.post` or `.dev` followed
  by a number. Nothing else may follow the release.

Two `heron` versions compare by these rules, in order:

1. The epoch, as a number.
2. The release, component by component as numbers, the shorter one taken as followed by
   zeros.
3. The suffix: `.dev` is older than `a`, which is older than `b`, then `rc`, then no suffix,
   then `.post`.
4. Two suffixes of the same kind, by their number.

### crane

An optional epoch and `:`, then an upstream part, then optionally `-` and a revision:
`1.2`, `1.2-3`, `2:0.9~rc1-1`, `1.10+dfsg.1`.

- The epoch is a number. A version without one has epoch 0.
- The upstream part starts with a digit. The upstream part and the revision are each one or
  more of the characters `0-9`, `A-Z`, `a-z`, `.`, `+` and `~`. A run of digits in either is
  at most 9 digits long and may have leading zeros.
- A version without a revision has revision `0`.

Two `crane` versions compare by the epoch, as a number, then the upstream parts, then the
revisions. Two parts compare by splitting each, from the left, into alternating runs: a run
of characters that are not digits (perhaps empty), then a run of digits (perhaps empty), and
so on to the end. Runs compare in turn, at the first pair that differs:

- Two digit runs compare as numbers; an empty run is 0.
- Two non-digit runs compare character by character. In this order, `~` is older than the
  end of a run, which is older than any letter; letters are older than `.`, which is older
  than `+`. Letters compare as strings.

## Plans

In a plan, the upgrades of one `wren`, `heron` or `crane` package to the same version take
one slot together, on however many deployments. Each upgrade of a `plain` package takes a
slot of its own. Rules 3 and 4 of §1 count slots, not upgrades:

3. … A plan's upgrades take at most `slots` slots, with at most one upgrade per deployment
   and package.
4. A plan's upgrades take fewer than `slots` slots only when no further upgrade allowed by 3
   would close an open exposure.

Upgrades of `heron libz` to `2.0` on `d1`, `d2` and `d3` take one slot; an upgrade of
`heron libz` to `2.1` on `d4` takes a second, and one of `crane libz` to `2.0` a third.

## Yanked releases

```
POST /yanks      feed
{"ecosystem": "heron", "package": "libz", "version": "2.0.0", "day": 9}
→ 200 {"yank": {"ecosystem": "heron", "package": "libz", "version": "2.0", "day": 9}}
```

The feed yanks a release that should no longer be installed. `ecosystem` is optional, as
for a release; `version` names a released version, and the answer names that release as it
was released. A version that has not been released is `409 unknown_release`; a release
already yanked is `409 already_yanked`. A yank takes an `Idempotency-Key` as in §12.

From the yank on, no plan upgrades to the yanked release: rule 3 of §1 allows only released
versions that are not yanked. A scan may still report a yanked release.

## Freezes

```
POST /freezes      team (own deployments), ops
{"deployment_id": "d1", "from": 12, "until": 15, "day": 10}
→ 201 {"freeze": {"deployment_id": "d1", "from": 12, "until": 15, "day": 10}}
```

`from` is a day, at least `day`; `until` is a day, at least `from`. An unknown deployment, or
another team's to a team, is `404 not_found`. A freeze takes an `Idempotency-Key` as in §12.

A deployment is frozen on every day from `from` to `until` of each of its freezes. On a day
it is frozen, a plan has no upgrade of it, whatever its windows (rule 3 of §1).

## Upgrades

`POST /_test/import` also accepts a document exported by the stage-1 service. Every package
in it is in `plain`, and the quarter continues from where the export left it. A response
completed before the export is repeated exactly as it was.

## Dashboard

`GET /dashboard` serves a page for the operations team and needs no token. It is served by
the service itself and loads nothing from any other host. Server-side and client-side rendering are both
permitted.

The page must expose the `data-testid` attributes below. Additional elements are permitted
and the visual design is the team's choice.

| `data-testid` | Element |
|---|---|
| `dashboard-token` | Text input for the ops token |
| `dashboard-open` | Button. Reads the fleet with the token in `dashboard-token` and shows it |
| `dashboard-refresh` | Button. Reads the fleet again, keeping the token and the ecosystem filter |
| `dashboard-error` | Visible, with a message, when the token is not the ops token. No part of the fleet is shown with it. Absent or hidden otherwise |
| `summary-day`, `summary-open-exposures`, `summary-overdue`, `summary-exploited-open`, `summary-risk` | The five fields of `GET /summary`, each as a plain decimal integer |
| `exposures-ecosystem` | `select` with five options, whose values are the empty string (every ecosystem) and the four ecosystems. Choosing one shows the matching exposures |
| `exposures` | Container. Its children are the exposure rows: the first 50 exposures of `GET /exposures` in the chosen ecosystem, in that order |
| `exposure-{deployment_id}/{advisory_id}` | One exposure's row |
| `exposure-{deployment_id}/{advisory_id}-package` | The ecosystem and the package, as `heron libz` |
| `exposure-{deployment_id}/{advisory_id}-version` | The exposure's `version` |
| `exposure-{deployment_id}/{advisory_id}-due` | The exposure's `fix_by`, as a plain decimal integer |
| `exposure-{deployment_id}/{advisory_id}-state` | `exploited` when the exposure is exploited, else `overdue` when it is overdue, else `open` |

Before `dashboard-open` succeeds, no `summary-*` or `exposure-*` element is visible.

## A starting policy

The policy of §14 applies, with every package in its ecosystem, every version compared in
that ecosystem's order, slots counted as in "Plans", no deployment frozen on the plan's day
and no yanked release. The version an upgrade moves to is the oldest that closes the
exposure and leaves the plan's upgrades taking at most `slots` slots; an exposure that no such version closes is passed over, and the walk goes on to the
end of the list. The upgrade it adds names the release as it was released.

LEDGER (full; identical text in factory/stage-2/LEDGER.md):
R1: Stage-1 requirements (R1-R25 of factory/stage-1/LEDGER.md: API, auth, idempotency, durability, export/import, objective) continue to apply with the changes below; stage-2/ starts as a copy of stage-1/ and stage-1/ and earlier stages stay unchanged | source: "The stage-1 requirements continue to apply, with the changes below." and "leave stage-1/ and every earlier stage unchanged"
R2: Ecosystems plain, wren, heron, crane; package = ecosystem+name; optional "ecosystem" on release, advisory and scan entries, default plain, other values 422; deployment may run same name in two ecosystems | source: "A package is its ecosystem and its name together"
R3: Every record naming a package carries its ecosystem (release, advisory, deployment packages, exposure, plan upgrades); deployment packages ordered by ecosystem then name as strings | source: "Every record that names a package carries its ecosystem beside it"
R4: GET /exposures optional query `ecosystem`; other value 422 | source: "`GET /exposures` takes one more optional query parameter, `ecosystem`"
R5: Per-ecosystem version syntax; text not a version of the ecosystem or longer than 64 chars is 422; range bounds in the advisory's ecosystem | source: "text that is not a version of the package's ecosystem, or is longer than 64 characters, is `422 validation_failed`"
R6: "Same version" = neither older; all comparisons and released-version rules use that equivalence | source: "Two versions are **the same version** when neither is older than the other, even when they are written differently."
R7: Versions kept as written by the request that gave them (releases, ranges, scan packages, exposure version, plan upgrade) | source: "Records keep a version as the request that gave it wrote it"
R8: plain version syntax/order as §3 | source: "As §3: `MAJOR.MINOR.PATCH`, three numbers separated by dots"
R9: wren syntax and order (pre-release, build metadata ignored, numeric < alphanumeric rules) | source: "Build metadata is ignored."
R10: heron syntax and order (epoch, 1-5 number release zero-padded, suffix dev<a<b<rc<none<post) | source: "`.dev` is older than `a`, which is older than `b`, then `rc`, then no suffix, then `.post`."
R11: crane syntax and order (epoch, upstream, revision, run-splitting compare with ~ < end < letters < . < +) | source: "`~` is older than the end of a run, which is older than any letter"
R12: Plan slots: upgrades of one wren/heron/crane package to the same version share one slot across deployments; each plain upgrade takes its own slot; rules 3 and 4 count slots; still at most one upgrade per deployment and package | source: "Rules 3 and 4 of §1 count slots, not upgrades"
R13: POST /yanks (feed): optional ecosystem, released version (same-version match), 200 {"yank":...} naming release as released; unreleased 409 unknown_release; repeat 409 already_yanked; Idempotency-Key; plans never upgrade to a yanked release from the yank on; scans may still report yanked | source: "From the yank on, no plan upgrades to the yanked release"
R14: POST /freezes (team own deployments, ops): from>=day, until>=from; 201 {"freeze":...}; unknown/other-team deployment 404; Idempotency-Key; frozen deployment (any day from..until of any freeze) gets no upgrades in a plan | source: "On a day it is frozen, a plan has no upgrade of it, whatever its windows"
R15: POST /_test/import also accepts a stage-1 service export: all packages plain, quarter continues, responses completed before export repeated exactly | source: "`POST /_test/import` also accepts a document exported by the stage-1 service."
R16: GET /dashboard served by the service itself, no token, loads nothing from any other host | source: "`GET /dashboard` serves a page for the operations team and needs no token."
R17: Dashboard data-testid elements: dashboard-token, dashboard-open, dashboard-refresh, dashboard-error (shown only for a non-ops token, no fleet shown), summary-day/-open-exposures/-overdue/-exploited-open/-risk as plain decimal integers, exposures-ecosystem select (values "", plain, wren, heron, crane), exposures container with first 50 exposure rows in order, per-row ids exposure-{d}/{a}, -package ("heron libz"), -version, -due (fix_by), -state (exploited|overdue|open); before open succeeds no summary-*/exposure-* element visible | source: "The page must expose the `data-testid` attributes below."
R18: Starting policy of §14 extended (ecosystem order, slot counting, no frozen deployment, no yanked release; version chosen = oldest that closes the exposure and keeps plan within slots; exposures no version closes are passed over) is only a baseline | source: "an exposure that no such version closes is passed over, and the walk goes on to the end of the list."
R19 (objective): plans minimise quarter loss beating the extended starting policy (policy-only scores 0), while obeying slot-counting rules 3 and 4, yanks and freezes (shared slots for wren/heron/crane make pooling upgrades valuable) | source: "the service is scored by simulated quarters, and a service that only does what the spec's starting policy says scores 0" (objective) measured by: C:/band-work/starfield-buildathon-2026/challenges/exposure/test/world_2.py (make_quarter, World, audit) and C:/band-work/starfield-buildathon-2026/challenges/exposure/test/held.py (quarter_score, score)
ASSUMPTION (R1): "stage-1 requirements" means the spec in factory/stage-1/TASK.md; where stage 2 changes a rule (slots, packages, ecosystem, versions) the stage-2 text wins.
ASSUMPTION (R13/R14): yank and freeze take "day" and are subject to stale_time and check order of §4, and share the Idempotency-Key rules of §12.

"""The Exposure service: state, request handling and the order of checks (spec §4).

Everything runs under one lock, so concurrent requests see and change state one at a time.
Every keyed request that reaches the idempotency stage is written to the journal before
its response leaves, so a killed process replays to the same state on start.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import threading
from urllib.parse import parse_qs, unquote

from . import dashboard, deps, planner
from .rules import (ApiError, compile_ranges, conflict, criticality_of, day_of, ecosystem_of,
                    fields, fix_by, ident, inside, integer, invalid, not_found, package_name,
                    ranges_of, requires_of, text, version_of, weight, windows_of, ID_RE)
from .versions import ECOSYSTEMS, is_ecosystem, key_of, order, split_key

EXPORT_FORMAT = "exposure-export"
EXPORT_VERSION = 3
STAGE_1_KEYS = {"teams", "callers", "ever", "deployments", "releases", "advisories", "open",
                "closed", "scans", "changes", "grants", "plans", "day", "idem"}
STAGE_2_KEYS = STAGE_1_KEYS | {"yanks", "freezes"}
RECORD = ("criticality", "windows", "packages", "last_scan_day")

KEYED = {"release", "advisory", "exploited", "scan", "change", "token", "plan", "yank",
         "freeze"}
ALLOWED = {
    "release": {"feed"}, "advisory": {"feed"}, "exploited": {"feed"}, "yank": {"feed"},
    "scan": {"scanner"}, "change": {"ops"}, "token": {"ops"}, "plan": {"ops"},
    "freeze": {"ops", "team"},
    "get_advisory": {"ops"}, "get_deployment": {"ops", "team"},
    "exposures": {"ops", "team"}, "summary": {"ops"},
}


def role_of(caller: str) -> str:
    return "team" if caller.startswith("team:") else caller


def canonical(raw: bytes):
    """The body a repeat is compared on: its JSON, or its bytes when it is not JSON."""
    try:
        return "J" + json.dumps(json.loads(raw.decode("utf-8")), sort_keys=True,
                                separators=(",", ":"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return "R" + raw.decode("latin-1")


def _reject_constant(name):
    raise ValueError(f"not JSON: {name}")


def parse_body(raw: bytes):
    try:
        return json.loads(raw.decode("utf-8"), parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise invalid("the body is not JSON") from None


def empty_state() -> dict:
    """Packages are named `<ecosystem>/<package>` throughout (see `versions.key_of`).

    `requires` holds what each release requires, by package key and version as released,
    for releases that require something. `history` keeps, for reads of the past (spec stage
    3), each deployment's record and each exposure as they changed: lists of [day, value]
    in day order, a value holding from its day on, None for an exposure not open. `floor`
    is the earliest day that may be read, set when an older service's export is imported."""
    return {"teams": {}, "callers": {}, "ever": [], "deployments": {}, "releases": {},
            "advisories": {}, "open": {}, "closed": [], "scans": [], "changes": [],
            "grants": [], "plans": {}, "day": 0, "idem": {}, "yanks": {}, "freezes": [],
            "requires": {}, "history": {"floor": None, "deployments": {}, "exposures": {}}}


def from_stage_2(state: dict) -> dict:
    """A stage-2 service's state as this one keeps it: its releases require nothing, and
    nothing before its last day can be read back (spec stage 3, "Upgrades")."""
    out = dict(state)
    out["requires"] = {}
    out["history"] = {"floor": state["day"], "deployments": {}, "exposures": {}}
    return out


def put(line: list, day: int, value) -> None:
    """Record that `value` holds from `day` on, in a history line of [day, value]."""
    if line and line[-1][1] == value:
        return
    if line and line[-1][0] == day:
        line.pop()
        if line and line[-1][1] == value:
            return
    line.append([day, value])


def value_at(line: list, day: int, missing=None):
    """What a history line held at the end of `day`."""
    low, high = 0, len(line)
    while low < high:
        middle = (low + high) // 2
        if line[middle][0] <= day:
            low = middle + 1
        else:
            high = middle
    return line[low - 1][1] if low else missing


def from_stage_1(state: dict) -> dict:
    """A stage-1 service's state as this one keeps it: every package in `plain` (spec stage
    2, "Upgrades"). Kept responses are left exactly as they were sent."""
    def plain(name):
        return key_of("plain", name)

    def tagged(row):
        return {"ecosystem": "plain", **row}

    out = dict(state)
    out["releases"] = {plain(p): dict(v) for p, v in state["releases"].items()}
    out["advisories"] = {a: tagged(row) for a, row in state["advisories"].items()}
    out["deployments"] = {d: {**row, "packages": {plain(p): v for p, v in row["packages"].items()}}
                          for d, row in state["deployments"].items()}
    out["open"] = {d: {a: tagged(e) for a, e in held.items()} for d, held in state["open"].items()}
    out["closed"] = [tagged(e) for e in state["closed"]]
    out["scans"] = [{**scan, "packages": [tagged(r) for r in scan["packages"]]}
                    for scan in state["scans"]]
    out["plans"] = {day: {**plan, "upgrades": [tagged(u) for u in plan["upgrades"]]}
                    for day, plan in state["plans"].items()}
    out["yanks"], out["freezes"] = {}, []
    return out


def dump(state: dict) -> str:
    return json.dumps(state, sort_keys=True, separators=(",", ":"))


def checksum(state: dict) -> str:
    return hashlib.sha256(dump(state).encode("utf-8")).hexdigest()


class Raw(bytes):
    """A response body already serialised as JSON."""


class Page(bytes):
    """A response body that is an HTML page."""


class Service:  # pylint: disable=too-many-public-methods
    """All of the service's state and behaviour; HTTP and storage sit outside."""

    def __init__(self, store=None, policy: dict | None = None):
        self.lock = threading.RLock()
        self.store = store
        self.policy = policy
        self.state = empty_state()
        self.calling = None
        self._index()
        if store is not None:
            store.load(self)

    # ---- indexes -------------------------------------------------------------------------

    def _index(self) -> None:
        """Rebuild the derived lookups from `self.state`."""
        s = self.state
        self.tokens = {token: caller for caller, token in s["callers"].items()}
        self.ever = set(s["ever"])
        self.sorted_releases = {}       # key -> [(order, text)], oldest first
        self.released = {}              # key -> {order: text}
        for key, versions in s["releases"].items():
            ecosystem = split_key(key)[0]
            pairs = sorted((order(ecosystem, v), v) for v in versions)
            self.sorted_releases[key] = pairs
            self.released[key] = {at: v for at, v in pairs}
        self.yanked = {(key, order(split_key(key)[0], v)) for key, gone in s["yanks"].items()
                       for v in gone}
        self.frozen = {}                # deployment -> [(from, until)]
        for freeze in s["freezes"]:
            self.frozen.setdefault(freeze["deployment_id"], []).append(
                (freeze["from"], freeze["until"]))
        self.needs = {}                 # (key, order) -> [(required key, compiled range)]
        for key, by_version in s["requires"].items():
            for version, wanted in by_version.items():
                self._need(key, version, wanted)
        self.by_package = {}
        self.compiled = {}
        for advisory_id, advisory in s["advisories"].items():
            key = key_of(advisory["ecosystem"], advisory["package"])
            self.by_package.setdefault(key, []).append(advisory_id)
            self.compiled[advisory_id] = compile_ranges(advisory["ranges"], advisory["ecosystem"])
        self.coverage = {}

    def _need(self, key: str, version: str, wanted: list) -> None:
        ecosystem = split_key(key)[0]
        self.needs[(key, order(ecosystem, version))] = [
            (key_of(ecosystem, r["package"]), compile_ranges([r["range"]], ecosystem))
            for r in wanted]

    def requirements(self, key: str, at) -> list:
        """What the release of package `key` at order `at` requires: [(key, compiled range)]."""
        return self.needs.get((key, at), ())

    def running(self, deployment_id: str) -> dict:
        """{key: order} of what a deployment runs."""
        return {key: self.at(key, v)
                for key, v in self.state["deployments"][deployment_id]["packages"].items()}

    def via(self, deployment_id: str) -> dict:
        """{key: top-level package names reaching it} for a deployment (stage 3)."""
        return deps.tops(self.running(deployment_id), self.requirements)

    def at(self, key: str, version: str):
        """The order of a version of package `key`."""
        return order(split_key(key)[0], version)

    def is_frozen(self, deployment_id: str, day: int) -> bool:
        return any(start <= day <= until for start, until in self.frozen.get(deployment_id, ()))

    def replace(self, state: dict) -> None:
        self.state = state
        self._index()

    # ---- the entry point -----------------------------------------------------------------

    def handle(self, method: str, target: str, headers: dict, raw: bytes):
        """One request: (status, payload or None). `headers` has lower-case names."""
        path, _, query = target.partition("?")
        with self.lock:
            try:
                return self._dispatch(method, path, query, headers, raw)
            except ApiError as error:
                return error.status, error.payload()

    def _dispatch(self, method, path, query, headers, raw):  # pylint: disable=too-many-return-statements,too-many-branches
        parts = [unquote(p) for p in path.split("/")[1:]] if path.startswith("/") else []
        if parts == ["health"] and method == "GET":
            return 200, {"status": "ok"}
        if parts == ["dashboard"] and method == "GET":
            return 200, Page(dashboard.PAGE)
        if len(parts) == 2 and parts[0] == "_test":
            if parts[1] == "reset" and method == "POST":
                return self.reset(raw)
            if parts[1] == "export" and method == "GET":
                return 200, self.export()
            if parts[1] == "import" and method == "POST":
                return self.import_(raw)
            raise not_found("no such endpoint")
        kind, ids = self._route(method, parts)
        caller = self._caller(headers)
        if role_of(caller) not in ALLOWED[kind]:
            raise ApiError(403, "forbidden", "this caller may not make this call")
        if kind in KEYED:
            return self.keyed(caller, kind, path, ids, headers.get("idempotency-key"), raw)
        return self._read(caller, kind, ids, query)

    @staticmethod
    def _route(method: str, parts: list):
        n = len(parts)
        table = {
            ("POST", 1, "releases"): "release", ("POST", 1, "advisories"): "advisory",
            ("POST", 1, "tokens"): "token", ("POST", 1, "plans"): "plan",
            ("POST", 1, "yanks"): "yank", ("POST", 1, "freezes"): "freeze",
            ("GET", 1, "exposures"): "exposures", ("GET", 1, "summary"): "summary",
            ("GET", 2, "advisories"): "get_advisory", ("GET", 2, "deployments"): "get_deployment",
        }
        if n in (1, 2) and (method, n, parts[0]) in table:
            return table[(method, n, parts[0])], parts[1:]
        if n == 3 and method == "POST":
            name = {("advisories", "exploited"): "exploited", ("deployments", "scans"): "scan",
                    ("deployments", "changes"): "change"}.get((parts[0], parts[2]))
            if name:
                return name, [parts[1]]
        known = {"releases", "advisories", "tokens", "plans", "exposures", "summary",
                 "deployments", "yanks", "freezes"}
        if parts and (parts[0] in known and n <= 3 or parts == ["dashboard"]):
            raise ApiError(405, "method_not_allowed", "method not allowed")
        raise not_found("no such endpoint")

    def _caller(self, headers: dict) -> str:
        value = headers.get("authorization")
        if value is None or not value.startswith("Bearer "):
            raise ApiError(401, "unauthenticated", "a bearer token is required")
        caller = self.tokens.get(value[len("Bearer "):])
        if caller is None:
            raise ApiError(401, "unauthenticated", "unknown token")
        return caller

    # ---- keyed requests (spec §12) ---------------------------------------------------------

    def keyed(self, caller, kind, path, ids, key, raw, replay=None, journal=True):  # pylint: disable=too-many-arguments,too-many-positional-arguments
        """Path ids, body, repeated key, stale_time, then state (spec §4). Every response from
        the body check on is kept under the key and journaled."""
        key_ok = isinstance(key, str) and 1 <= len(key) <= 200
        records = self.state["idem"].setdefault(caller, {})
        body_id = canonical(raw)
        try:
            self._path_ids(kind, ids)
            if not key_ok:
                raise invalid("an Idempotency-Key header of 1 to 200 characters is required")
            body = self._validate(kind, parse_body(raw))
        except ApiError as error:
            if not key_ok or key in records:
                return error.status, error.payload()
            return self._keep(caller, path, key, body_id, raw, error.status, error.payload(),
                              None, journal)
        if key in records:
            seen = records[key]
            if seen["path"] == path and seen["body"] == body_id:
                return seen["status"], seen["response"]
            raise conflict("idempotency_key_reuse", "this key was used for another request")
        day = body["day"]
        try:
            if day < self.state["day"]:
                raise conflict("stale_time", f"day {day} is before day {self.state['day']}")
            self.calling = caller
            status, response = getattr(self, f"do_{kind}")(ids, body, replay)
        except ApiError as error:
            status, response = error.status, error.payload()
        if status in (200, 201):
            self.state["day"] = max(self.state["day"], day)
        plan = response["plan"]["upgrades"] if kind == "plan" and status == 201 else None
        return self._keep(caller, path, key, body_id, raw, status, response, plan, journal)

    def _keep(self, caller, path, key, body_id, raw, status, response, plan, journal):  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self.state["idem"].setdefault(caller, {})[key] = {
            "path": path, "body": body_id, "status": status, "response": response}
        if journal and self.store is not None:
            self.store.append({"caller": caller, "path": path, "key": key,
                               "raw": raw.decode("latin-1"), "plan": plan})
        return status, response

    def replay(self, entry: dict) -> None:
        """Apply one journal entry again, as on start after a restart."""
        path, caller = entry["path"], entry["caller"]
        parts = [unquote(p) for p in path.split("/")[1:]]
        kind, ids = self._route("POST", parts)
        self.keyed(caller, kind, path, ids, entry["key"], entry["raw"].encode("latin-1"),
                   replay=entry.get("plan"), journal=False)

    def _path_ids(self, kind: str, ids: list) -> None:
        if kind == "exploited" and ids[0] not in self.state["advisories"]:
            raise not_found("unknown advisory")
        if kind in ("scan", "change") and ids[0] not in self.state["deployments"]:
            raise not_found("unknown deployment")

    def _validate(self, kind: str, body) -> dict:  # pylint: disable=too-many-branches
        if kind in ("release", "yank"):
            fields(body, ("package", "version", "day"),
                   ("ecosystem", "requires") if kind == "release" else ("ecosystem",))
            package_name(body["package"])
            version_of(body["version"], ecosystem=ecosystem_of(body))
            if kind == "release":
                requires_of(body.get("requires", []), ecosystem_of(body), body["package"])
        elif kind == "advisory":
            fields(body, ("advisory_id", "package", "ranges", "severity", "likelihood", "day"),
                   ("ecosystem",))
            ident(body["advisory_id"], "advisory_id")
            package_name(body["package"])
            ranges_of(body["ranges"], ecosystem_of(body))
            integer(body["severity"], "severity", 0, 100)
            integer(body["likelihood"], "likelihood", 0, 1000)
        elif kind == "exploited":
            fields(body, ("day",))
        elif kind == "scan":
            fields(body, ("day", "packages"))
            if not isinstance(body["packages"], list):
                raise invalid("packages must be a list")
            seen = set()
            for row in body["packages"]:
                fields(row, ("package", "version"), ("ecosystem",), what="package entry")
                package_name(row["package"])
                ecosystem = ecosystem_of(row)
                version_of(row["version"], ecosystem=ecosystem)
                key = key_of(ecosystem, row["package"])
                if key in seen:
                    raise invalid(f"package {ecosystem} {row['package']} is listed twice")
                seen.add(key)
        elif kind == "change":
            fields(body, ("day",), ("criticality", "windows"))
            if "criticality" not in body and "windows" not in body:
                raise invalid("a change needs criticality or windows")
            if "criticality" in body:
                criticality_of(body["criticality"])
            if "windows" in body:
                windows_of(body["windows"])
        elif kind == "token":
            if not isinstance(body, dict):
                raise invalid("body must be an object")
            if ("role" in body) == ("team_id" in body):
                raise invalid("name exactly one of role and team_id")
            fields(body, ("token", "day", "role" if "role" in body else "team_id"))
            text(body["token"], "token")
            if "role" in body and body["role"] not in ("feed", "scanner"):
                raise invalid("role must be feed or scanner")
            if "team_id" in body:
                ident(body["team_id"], "team_id")
        elif kind == "plan":
            fields(body, ("day", "slots"))
            integer(body["slots"], "slots", 0, 1000)
        elif kind == "freeze":
            fields(body, ("deployment_id", "from", "until", "day"))
            ident(body["deployment_id"], "deployment_id")
            day = day_of(body)
            integer(body["from"], "from", day)
            integer(body["until"], "until", body["from"])
        day_of(body)
        return body

    # ---- state changes ---------------------------------------------------------------------

    def do_token(self, _ids, body, _replay):
        s = self.state
        if "team_id" in body:
            if body["team_id"] not in s["teams"]:
                raise not_found("unknown team")
            caller, shown = f"team:{body['team_id']}", {"team_id": body["team_id"]}
        else:
            caller, shown = body["role"], {"role": body["role"]}
        if body["token"] in self.ever:
            raise conflict("token_taken", "this token is or was held")
        old = s["callers"].get(caller)
        if old is not None:
            self.tokens.pop(old, None)
        s["callers"][caller] = body["token"]
        self.tokens[body["token"]] = caller
        s["ever"].append(body["token"])
        self.ever.add(body["token"])
        s["grants"].append({"caller": caller, "day": body["day"]})
        return 200, {"token": {**shown, "day": body["day"]}}

    def do_release(self, _ids, body, _replay):
        ecosystem, package, version = ecosystem_of(body), body["package"], body["version"]
        key, at = key_of(ecosystem, package), order(ecosystem, version)
        if at in self.released.get(key, {}):
            raise conflict("already_released", "this version is already released")
        wanted = requires_of(body.get("requires", []), ecosystem, package)
        self.state["releases"].setdefault(key, {})[version] = body["day"]
        if wanted:
            self.state["requires"].setdefault(key, {})[version] = wanted
            self._need(key, version, wanted)
        bisect.insort(self.sorted_releases.setdefault(key, []), (at, version))
        self.released.setdefault(key, {})[at] = version
        self.coverage.pop(key, None)
        return 201, {"release": {"ecosystem": ecosystem, "package": package, "version": version,
                                 "day": body["day"], "requires": wanted}}

    def do_yank(self, _ids, body, _replay):
        ecosystem, package = ecosystem_of(body), body["package"]
        key, at = key_of(ecosystem, package), order(ecosystem, body["version"])
        release = self.released.get(key, {}).get(at)
        if release is None:
            raise conflict("unknown_release", f"{ecosystem} {package} {body['version']} "
                                              "is not released")
        if (key, at) in self.yanked:
            raise conflict("already_yanked", "this release is already yanked")
        self.state["yanks"].setdefault(key, {})[release] = body["day"]
        self.yanked.add((key, at))
        return 200, {"yank": {"ecosystem": ecosystem, "package": package, "version": release,
                              "day": body["day"]}}

    def do_freeze(self, _ids, body, _replay):
        deployment_id = body["deployment_id"]
        if not self._visible(self.calling, deployment_id):
            raise not_found("unknown deployment")
        freeze = {"deployment_id": deployment_id, "from": body["from"], "until": body["until"],
                  "day": body["day"]}
        self.state["freezes"].append(freeze)
        self.frozen.setdefault(deployment_id, []).append((body["from"], body["until"]))
        return 201, {"freeze": dict(freeze)}

    def do_advisory(self, _ids, body, _replay):
        s = self.state
        advisory_id, package, day = body["advisory_id"], body["package"], body["day"]
        ecosystem = ecosystem_of(body)
        key = key_of(ecosystem, package)
        if advisory_id in s["advisories"]:
            raise conflict("already_exists", "this advisory is already published")
        advisory = {"advisory_id": advisory_id, "ecosystem": ecosystem, "package": package,
                    "ranges": ranges_of(body["ranges"], ecosystem), "severity": body["severity"],
                    "likelihood": body["likelihood"], "published_day": day,
                    "exploited_day": None}
        s["advisories"][advisory_id] = advisory
        self.by_package.setdefault(key, []).append(advisory_id)
        self.compiled[advisory_id] = compile_ranges(advisory["ranges"], ecosystem)
        self.coverage.pop(key, None)
        for deployment_id, deployment in s["deployments"].items():
            running = deployment["packages"].get(key)
            if running is not None and inside(order(ecosystem, running),
                                              self.compiled[advisory_id]):
                s["open"].setdefault(deployment_id, {})[advisory_id] = {
                    "ecosystem": ecosystem, "package": package, "version": running,
                    "via": self.via(deployment_id)[key],
                    "opened_day": day, "fix_by": fix_by(day, advisory["severity"])}
                self._note(deployment_id, day)
        return 201, {"advisory": dict(advisory)}

    def do_exploited(self, ids, body, _replay):
        advisory = self.state["advisories"][ids[0]]
        if advisory["exploited_day"] is not None:
            raise conflict("already_exploited", "this advisory is already flagged")
        advisory["exploited_day"] = body["day"]
        return 200, {"advisory": dict(advisory)}

    def do_scan(self, ids, body, _replay):
        s = self.state
        deployment_id, day = ids[0], body["day"]
        rows = [{"ecosystem": ecosystem_of(row), "package": row["package"],
                 "version": row["version"]} for row in body["packages"]]
        for row in rows:
            key = key_of(row["ecosystem"], row["package"])
            if order(row["ecosystem"], row["version"]) not in self.released.get(key, {}):
                raise conflict("unknown_release", f"{row['ecosystem']} {row['package']} "
                                                  f"{row['version']} is not released")
        deployment = s["deployments"][deployment_id]
        deployment["packages"] = {key_of(r["ecosystem"], r["package"]): r["version"] for r in rows}
        deployment["last_scan_day"] = day
        s["scans"].append({"deployment_id": deployment_id, "day": day, "packages": rows})
        self._expose(deployment_id, day)
        self._note(deployment_id, day)
        return 200, {"deployment": self.record(deployment_id)}

    def _expose(self, deployment_id: str, day: int) -> None:
        """Open and close a deployment's exposures after what it runs changed (spec §9)."""
        s = self.state
        holding = {}
        for key, running in s["deployments"][deployment_id]["packages"].items():
            at = self.at(key, running)
            for advisory_id in self.by_package.get(key, ()):
                if inside(at, self.compiled[advisory_id]):
                    holding[advisory_id] = (key, running)
        held = s["open"].setdefault(deployment_id, {})
        via = self.via(deployment_id) if holding else {}
        for advisory_id in [a for a in held if a not in holding]:
            gone = held.pop(advisory_id)
            s["closed"].append({"deployment_id": deployment_id, "advisory_id": advisory_id,
                                **gone, "closed_day": day})
        for advisory_id, (key, running) in holding.items():
            if advisory_id in held:
                held[advisory_id]["version"] = running
                held[advisory_id]["via"] = via[key]
            else:
                ecosystem, package = split_key(key)
                held[advisory_id] = {"ecosystem": ecosystem, "package": package,
                                     "version": running, "via": via[key], "opened_day": day,
                                     "fix_by": fix_by(day, s["advisories"][advisory_id]["severity"])}

    def _note(self, deployment_id: str, day: int) -> None:
        """Keep, for reads of the past, a deployment's record and its exposures as they stand
        once a request of `day` has changed them."""
        history = self.state["history"]
        record = self.record(deployment_id)
        put(history["deployments"].setdefault(deployment_id, []), day,
            {name: record[name] for name in RECORD})
        lines = history["exposures"].setdefault(deployment_id, {})
        held = self.state["open"].get(deployment_id, {})
        for advisory_id, e in held.items():
            put(lines.setdefault(advisory_id, []), day,
                [e["version"], list(e["via"]), e["opened_day"], e["fix_by"]])
        for advisory_id, line in lines.items():
            if advisory_id not in held and line[-1][1] is not None:
                put(line, day, None)

    def do_change(self, ids, body, _replay):
        deployment = self.state["deployments"][ids[0]]
        change = {"deployment_id": ids[0], "day": body["day"]}
        if "criticality" in body:
            deployment["criticality"] = change["criticality"] = body["criticality"]
        if "windows" in body:
            deployment["windows"] = list(body["windows"])
            change["windows"] = list(body["windows"])
        self.state["changes"].append(change)
        self._note(ids[0], body["day"])
        return 200, {"deployment": self.record(ids[0])}

    def do_plan(self, _ids, body, replay):
        day, slots = body["day"], body["slots"]
        plans = self.state["plans"]
        if str(day) in plans:
            raise conflict("already_planned", f"day {day} already has a plan")
        upgrades = replay if replay is not None else planner.plan(self, day, slots, self.policy)
        plan = {"day": day, "slots": slots, "upgrades": [dict(u) for u in upgrades]}
        plans[str(day)] = plan
        return 201, {"plan": plan}

    # ---- reads -----------------------------------------------------------------------------

    def record(self, deployment_id: str) -> dict:
        d = self.state["deployments"][deployment_id]
        return {"deployment_id": deployment_id, "team_id": d["team_id"],
                "criticality": d["criticality"], "windows": list(d["windows"]),
                "packages": [{"ecosystem": e, "package": p, "version": v} for (e, p), v in
                             sorted((split_key(k), v) for k, v in d["packages"].items())],
                "last_scan_day": d["last_scan_day"]}

    def _visible(self, caller: str, deployment_id: str) -> bool:
        deployment = self.state["deployments"].get(deployment_id)
        if deployment is None:
            return False
        return role_of(caller) == "ops" or caller == f"team:{deployment['team_id']}"

    def exposure_row(self, deployment_id: str, advisory_id: str, e: dict) -> dict:
        advisory = self.state["advisories"][advisory_id]
        return {"deployment_id": deployment_id, "advisory_id": advisory_id,
                "ecosystem": e["ecosystem"], "package": e["package"], "version": e["version"],
                "opened_day": e["opened_day"],
                "via": list(e["via"]),
                "fix_by": e["fix_by"], "exploited": advisory["exploited_day"] is not None,
                "overdue": self.state["day"] > e["fix_by"]}

    def _as_of(self, params: dict):
        """The `as_of` query parameter (spec stage 3, "Reading the past"), or None."""
        if "as_of" not in params:
            return None
        raw = params["as_of"][0]
        top = self.state["day"]
        floor = self.state["history"]["floor"] or 0
        if not raw.isascii() or not (raw.isdigit() or (raw[:1] == "-" and raw[1:].isdigit())) \
                or not floor <= int(raw) <= top:
            raise invalid(f"as_of must be a day from {floor} to {top}")
        return int(raw)

    def record_at(self, deployment_id: str, day: int) -> dict:
        """A deployment's record as it stood at the end of `day`."""
        d = self.state["deployments"][deployment_id]
        line = self.state["history"]["deployments"].get(deployment_id, [])
        then = value_at(line, day)
        if then is None:                    # not kept: as it stands now
            return self.record(deployment_id)
        return {"deployment_id": deployment_id, "team_id": d["team_id"],
                **{name: then[name] for name in RECORD}}

    def held_at(self, deployment_id: str, day: int) -> dict:
        """{advisory: [version, via, opened_day, fix_by]} open at the end of `day`."""
        lines = self.state["history"]["exposures"].get(deployment_id, {})
        found = {}
        for advisory_id, line in lines.items():
            then = value_at(line, day)
            if then is not None:
                found[advisory_id] = then
        return found

    def row_at(self, deployment_id: str, advisory_id: str, then: list, day: int) -> dict:
        advisory = self.state["advisories"][advisory_id]
        version, via, opened_day, due = then
        exploited = advisory["exploited_day"]
        return {"deployment_id": deployment_id, "advisory_id": advisory_id,
                "ecosystem": advisory["ecosystem"], "package": advisory["package"],
                "version": version, "via": list(via), "opened_day": opened_day, "fix_by": due,
                "exploited": exploited is not None and exploited <= day, "overdue": day > due}

    def _read(self, caller, kind, ids, query):  # pylint: disable=too-many-branches,too-many-locals
        s = self.state
        params = parse_qs(query, keep_blank_values=True)
        if kind == "get_advisory":
            if ids[0] not in s["advisories"]:
                raise not_found("unknown advisory")
            return 200, {"advisory": dict(s["advisories"][ids[0]])}
        if kind == "get_deployment":
            if not self._visible(caller, ids[0]):
                raise not_found("unknown deployment")
            day = self._as_of(params)
            if day is not None:
                return 200, {"deployment": self.record_at(ids[0], day)}
            return 200, {"deployment": self.record(ids[0])}
        if kind == "summary":
            return 200, self.summary(self._as_of(params))
        limit = 100
        if "limit" in params:
            raw = params["limit"][0]
            if not raw.isascii() or not (raw.isdigit() or (raw[:1] == "-" and raw[1:].isdigit())):
                raise invalid("limit must be an integer from 1 to 500")
            limit = int(raw)
            if not 1 <= limit <= 500:
                raise invalid("limit must be an integer from 1 to 500")
        after = None
        if "after" in params:
            pieces = params["after"][0].split("/")
            if len(pieces) != 2 or not all(ID_RE.fullmatch(p) for p in pieces):
                raise invalid("after must be <deployment_id>/<advisory_id>")
            after = tuple(pieces)
        as_of = self._as_of(params)
        ecosystem = None
        if "ecosystem" in params:
            ecosystem = params["ecosystem"][0]
            if not is_ecosystem(ecosystem):
                raise invalid("ecosystem must be one of " + ", ".join(ECOSYSTEMS))
        if "deployment_id" in params:
            deployment_id = params["deployment_id"][0]
            if not self._visible(caller, deployment_id):
                raise not_found("unknown deployment")
            chosen = [deployment_id]
        elif role_of(caller) == "ops":
            chosen = list(s["deployments"]) if as_of is not None else list(s["open"])
        else:
            team = caller[len("team:"):]
            chosen = [d for d in (s["deployments"] if as_of is not None else s["open"])
                      if s["deployments"][d]["team_id"] == team]
        if as_of is not None:
            then = {d: self.held_at(d, as_of) for d in chosen}
            pairs = sorted((d, a) for d in chosen for a in then[d]
                           if ecosystem is None
                           or s["advisories"][a]["ecosystem"] == ecosystem)
        else:
            pairs = sorted((d, a) for d in chosen for a, e in s["open"].get(d, {}).items()
                           if ecosystem is None or e["ecosystem"] == ecosystem)
        if after is not None:
            pairs = pairs[bisect.bisect_right(pairs, after):]
        if as_of is not None:
            rows = [self.row_at(d, a, then[d][a], as_of) for d, a in pairs[:limit]]
        else:
            rows = [self.exposure_row(d, a, s["open"][d][a]) for d, a in pairs[:limit]]
        return 200, {"exposures": rows, "has_more": len(pairs) > limit}

    def summary(self, as_of: int | None = None) -> dict:
        s = self.state
        day = s["day"] if as_of is None else as_of
        count = overdue = exploited = risk = 0
        for deployment_id in s["deployments"] if as_of is not None else s["open"]:
            if as_of is None:
                criticality = s["deployments"][deployment_id]["criticality"]
                held = {a: e["fix_by"] for a, e in s["open"][deployment_id].items()}
            else:
                criticality = self.record_at(deployment_id, as_of)["criticality"]
                held = {a: then[3] for a, then in self.held_at(deployment_id, as_of).items()}
            for advisory_id, due in held.items():
                advisory = s["advisories"][advisory_id]
                flagged = advisory["exploited_day"]
                count += 1
                overdue += day > due
                exploited += flagged is not None and flagged <= day
                risk += weight(criticality, advisory["severity"], flagged, day, due)
        return {"day": day, "open_exposures": count, "overdue": overdue,
                "exploited_open": exploited, "risk": risk}

    # ---- reset and state transfer (spec §4, §13) -------------------------------------------

    def reset(self, raw: bytes):
        body = parse_body(raw)
        fields(body, ("teams", "deployments", "feed_token", "scanner_token", "ops_token"))
        state = empty_state()
        if not isinstance(body["teams"], list) or not isinstance(body["deployments"], list):
            raise invalid("teams and deployments must be lists")
        tokens = []
        for team in body["teams"]:
            fields(team, ("team_id", "token"), what="team")
            team_id = ident(team["team_id"], "team_id")
            if team_id in state["teams"]:
                raise invalid(f"team {team_id} is listed twice")
            state["teams"][team_id] = {"team_id": team_id}
            state["callers"][f"team:{team_id}"] = text(team["token"], "token")
            tokens.append(team["token"])
        for role in ("feed", "scanner", "ops"):
            state["callers"][role] = text(body[f"{role}_token"], f"{role}_token")
            tokens.append(body[f"{role}_token"])
        if len(set(tokens)) != len(tokens):
            raise invalid("tokens must be unique")
        for row in body["deployments"]:
            fields(row, ("deployment_id", "team_id", "criticality", "windows"), what="deployment")
            deployment_id = ident(row["deployment_id"], "deployment_id")
            if deployment_id in state["deployments"]:
                raise invalid(f"deployment {deployment_id} is listed twice")
            if not isinstance(row["team_id"], str) or row["team_id"] not in state["teams"]:
                raise invalid(f"deployment {deployment_id} names an unknown team")
            state["deployments"][deployment_id] = {
                "team_id": row["team_id"], "criticality": criticality_of(row["criticality"]),
                "windows": windows_of(row["windows"]), "packages": {}, "last_scan_day": None}
        state["ever"] = list(tokens)
        self.replace(state)
        for deployment_id in state["deployments"]:
            self._note(deployment_id, 0)
        if self.store is not None:
            self.store.snapshot(self.state)
        return 204, None

    def _take_over(self) -> None:
        """After an older service's state is imported: every open exposure names the
        top-level packages that reach it, and history starts at the document's last day."""
        s = self.state
        for deployment_id, held in s["open"].items():
            via = self.via(deployment_id) if held else {}
            for e in held.values():
                e["via"] = via[key_of(e["ecosystem"], e["package"])]
        for deployment_id in s["deployments"]:
            self._note(deployment_id, s["day"])

    def export(self) -> Raw:
        """The export document, serialised: the state is written once and its checksum is
        taken over exactly that text."""
        text = dump(self.state)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return Raw(('{"format":%s,"version":%d,"checksum":"%s","state":%s}' % (
            json.dumps(EXPORT_FORMAT), EXPORT_VERSION, digest, text)).encode("utf-8"))

    def import_(self, raw: bytes):
        document = parse_body(raw)
        try:
            fields(document, ("format", "version", "state", "checksum"))
            version = document["version"]
            if document["format"] != EXPORT_FORMAT or version not in (1, 2, EXPORT_VERSION) or \
                    isinstance(version, bool):
                raise invalid("not an export of this service")
            state = document["state"]
            wanted = {1: STAGE_1_KEYS, 2: STAGE_2_KEYS}.get(version, set(empty_state()))
            if not isinstance(state, dict) or document["checksum"] != checksum(state) or \
                    set(state) != wanted:
                raise invalid("not an export of this service")
            if version == 1:                    # a stage-1 service's export
                state = from_stage_1(state)
            if version < EXPORT_VERSION:        # an export of stage 1 or 2
                state = from_stage_2(state)
            previous = self.state
            try:
                self.replace(state)
                if version < EXPORT_VERSION:
                    self._take_over()
            except Exception:  # pylint: disable=broad-exception-caught
                self.replace(previous)
                raise invalid("not an export of this service") from None
        except ApiError:
            raise
        except Exception:  # pylint: disable=broad-exception-caught
            raise invalid("not an export of this service") from None
        if self.store is not None:
            self.store.snapshot(self.state)
        return 204, None

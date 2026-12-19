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

from . import planner
from .rules import (ApiError, compile_ranges, conflict, criticality_of, day_of, fields,
                    fix_by, ident, inside, integer, invalid, not_found, package_name,
                    parse_version, ranges_of, text, version_of, weight, windows_of, ID_RE)

EXPORT_FORMAT = "exposure-export"
EXPORT_VERSION = 1

KEYED = {"release", "advisory", "exploited", "scan", "change", "token", "plan"}
ALLOWED = {
    "release": {"feed"}, "advisory": {"feed"}, "exploited": {"feed"},
    "scan": {"scanner"}, "change": {"ops"}, "token": {"ops"}, "plan": {"ops"},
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
    return {"teams": {}, "callers": {}, "ever": [], "deployments": {}, "releases": {},
            "advisories": {}, "open": {}, "closed": [], "scans": [], "changes": [],
            "grants": [], "plans": {}, "day": 0, "idem": {}}


def dump(state: dict) -> str:
    return json.dumps(state, sort_keys=True, separators=(",", ":"))


def checksum(state: dict) -> str:
    return hashlib.sha256(dump(state).encode("utf-8")).hexdigest()


class Raw(bytes):
    """A response body already serialised as JSON."""


class Service:  # pylint: disable=too-many-public-methods
    """All of the service's state and behaviour; HTTP and storage sit outside."""

    def __init__(self, store=None, policy: dict | None = None):
        self.lock = threading.RLock()
        self.store = store
        self.policy = policy
        self.state = empty_state()
        self._index()
        if store is not None:
            store.load(self)

    # ---- indexes -------------------------------------------------------------------------

    def _index(self) -> None:
        """Rebuild the derived lookups from `self.state`."""
        s = self.state
        self.tokens = {token: caller for caller, token in s["callers"].items()}
        self.ever = set(s["ever"])
        self.sorted_releases = {}
        for package, versions in s["releases"].items():
            self.sorted_releases[package] = sorted((parse_version(v), v) for v in versions)
        self.by_package = {}
        self.compiled = {}
        for advisory_id, advisory in s["advisories"].items():
            self.by_package.setdefault(advisory["package"], []).append(advisory_id)
            self.compiled[advisory_id] = compile_ranges(advisory["ranges"])
        self.coverage = {}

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
                 "deployments"}
        if parts and parts[0] in known and n <= 3:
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
        if kind == "release":
            fields(body, ("package", "version", "day"))
            package_name(body["package"])
            version_of(body["version"])
        elif kind == "advisory":
            fields(body, ("advisory_id", "package", "ranges", "severity", "likelihood", "day"))
            ident(body["advisory_id"], "advisory_id")
            package_name(body["package"])
            ranges_of(body["ranges"])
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
                fields(row, ("package", "version"), what="package entry")
                package_name(row["package"])
                version_of(row["version"])
                if row["package"] in seen:
                    raise invalid(f"package {row['package']} is listed twice")
                seen.add(row["package"])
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
        package, version = body["package"], body["version"]
        versions = self.state["releases"].setdefault(package, {})
        if version in versions:
            raise conflict("already_released", "this version is already released")
        versions[version] = body["day"]
        bisect.insort(self.sorted_releases.setdefault(package, []),
                      (parse_version(version), version))
        self.coverage.pop(package, None)
        return 201, {"release": {"package": package, "version": version, "day": body["day"]}}

    def do_advisory(self, _ids, body, _replay):
        s = self.state
        advisory_id, package, day = body["advisory_id"], body["package"], body["day"]
        if advisory_id in s["advisories"]:
            raise conflict("already_exists", "this advisory is already published")
        advisory = {"advisory_id": advisory_id, "package": package,
                    "ranges": ranges_of(body["ranges"]), "severity": body["severity"],
                    "likelihood": body["likelihood"], "published_day": day,
                    "exploited_day": None}
        s["advisories"][advisory_id] = advisory
        self.by_package.setdefault(package, []).append(advisory_id)
        self.compiled[advisory_id] = compile_ranges(advisory["ranges"])
        self.coverage.pop(package, None)
        for deployment_id, deployment in s["deployments"].items():
            running = deployment["packages"].get(package)
            if running is not None and inside(parse_version(running), self.compiled[advisory_id]):
                s["open"].setdefault(deployment_id, {})[advisory_id] = {
                    "package": package, "version": running, "opened_day": day,
                    "fix_by": fix_by(day, advisory["severity"])}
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
        for row in body["packages"]:
            if row["version"] not in s["releases"].get(row["package"], {}):
                raise conflict("unknown_release",
                               f"{row['package']} {row['version']} is not released")
        deployment = s["deployments"][deployment_id]
        deployment["packages"] = {row["package"]: row["version"] for row in body["packages"]}
        deployment["last_scan_day"] = day
        s["scans"].append({"deployment_id": deployment_id, "day": day,
                           "packages": [dict(row) for row in body["packages"]]})
        self._expose(deployment_id, day)
        return 200, {"deployment": self.record(deployment_id)}

    def _expose(self, deployment_id: str, day: int) -> None:
        """Open and close a deployment's exposures after what it runs changed (spec §9)."""
        s = self.state
        holding = {}
        for package, running in s["deployments"][deployment_id]["packages"].items():
            at = parse_version(running)
            for advisory_id in self.by_package.get(package, ()):
                if inside(at, self.compiled[advisory_id]):
                    holding[advisory_id] = (package, running)
        held = s["open"].setdefault(deployment_id, {})
        for advisory_id in [a for a in held if a not in holding]:
            gone = held.pop(advisory_id)
            s["closed"].append({"deployment_id": deployment_id, "advisory_id": advisory_id,
                                **gone, "closed_day": day})
        for advisory_id, (package, running) in holding.items():
            if advisory_id in held:
                held[advisory_id]["version"] = running
            else:
                held[advisory_id] = {"package": package, "version": running, "opened_day": day,
                                     "fix_by": fix_by(day, s["advisories"][advisory_id]["severity"])}

    def do_change(self, ids, body, _replay):
        deployment = self.state["deployments"][ids[0]]
        change = {"deployment_id": ids[0], "day": body["day"]}
        if "criticality" in body:
            deployment["criticality"] = change["criticality"] = body["criticality"]
        if "windows" in body:
            deployment["windows"] = list(body["windows"])
            change["windows"] = list(body["windows"])
        self.state["changes"].append(change)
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
                "packages": [{"package": p, "version": v} for p, v in sorted(d["packages"].items())],
                "last_scan_day": d["last_scan_day"]}

    def _visible(self, caller: str, deployment_id: str) -> bool:
        deployment = self.state["deployments"].get(deployment_id)
        if deployment is None:
            return False
        return role_of(caller) == "ops" or caller == f"team:{deployment['team_id']}"

    def exposure_row(self, deployment_id: str, advisory_id: str, e: dict) -> dict:
        advisory = self.state["advisories"][advisory_id]
        return {"deployment_id": deployment_id, "advisory_id": advisory_id,
                "package": e["package"], "version": e["version"], "opened_day": e["opened_day"],
                "fix_by": e["fix_by"], "exploited": advisory["exploited_day"] is not None,
                "overdue": self.state["day"] > e["fix_by"]}

    def _read(self, caller, kind, ids, query):  # pylint: disable=too-many-branches
        s = self.state
        if kind == "get_advisory":
            if ids[0] not in s["advisories"]:
                raise not_found("unknown advisory")
            return 200, {"advisory": dict(s["advisories"][ids[0]])}
        if kind == "get_deployment":
            if not self._visible(caller, ids[0]):
                raise not_found("unknown deployment")
            return 200, {"deployment": self.record(ids[0])}
        if kind == "summary":
            return 200, self.summary()
        params = parse_qs(query, keep_blank_values=True)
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
        if "deployment_id" in params:
            deployment_id = params["deployment_id"][0]
            if not self._visible(caller, deployment_id):
                raise not_found("unknown deployment")
            chosen = [deployment_id]
        elif role_of(caller) == "ops":
            chosen = list(s["open"])
        else:
            team = caller[len("team:"):]
            chosen = [d for d in s["open"] if s["deployments"][d]["team_id"] == team]
        pairs = sorted((d, a) for d in chosen for a in s["open"].get(d, {}))
        if after is not None:
            pairs = pairs[bisect.bisect_right(pairs, after):]
        rows = [self.exposure_row(d, a, s["open"][d][a]) for d, a in pairs[:limit]]
        return 200, {"exposures": rows, "has_more": len(pairs) > limit}

    def summary(self) -> dict:
        s = self.state
        day = s["day"]
        count = overdue = exploited = risk = 0
        for deployment_id, held in s["open"].items():
            criticality = s["deployments"][deployment_id]["criticality"]
            for advisory_id, e in held.items():
                advisory = s["advisories"][advisory_id]
                count += 1
                overdue += day > e["fix_by"]
                exploited += advisory["exploited_day"] is not None
                risk += weight(criticality, advisory["severity"], advisory["exploited_day"],
                               day, e["fix_by"])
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
        if self.store is not None:
            self.store.snapshot(self.state)
        return 204, None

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
            if document["format"] != EXPORT_FORMAT or document["version"] != EXPORT_VERSION:
                raise invalid("not an export of this service")
            state = document["state"]
            if not isinstance(state, dict) or document["checksum"] != checksum(state) or \
                    set(state) != set(empty_state()):
                raise invalid("not an export of this service")
            previous = self.state
            try:
                self.replace(state)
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

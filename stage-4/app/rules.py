"""Shared rules: errors, validation helpers, versions, ranges, weights (spec §3, §4, §9, §11;
stage 2: versions per ecosystem)."""
from __future__ import annotations

import re

from .versions import ECOSYSTEMS, LONGEST, is_ecosystem, order

PACKAGE_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")

EXPLOITED = 10
OVERDUE = 5
BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))


class ApiError(Exception):
    """A refusal: an HTTP status, an error code and a message."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message

    def payload(self) -> dict:
        return {"error": {"code": self.code, "message": self.message}}


def invalid(message: str) -> ApiError:
    return ApiError(422, "validation_failed", message)


def not_found(message: str = "not found") -> ApiError:
    return ApiError(404, "not_found", message)


def conflict(code: str, message: str) -> ApiError:
    return ApiError(409, code, message)


# --- shapes -----------------------------------------------------------------------------

def fields(body, required: tuple, optional: tuple = (), what: str = "body") -> dict:
    """`body` must be an object with every `required` field and nothing beyond `optional`."""
    if not isinstance(body, dict):
        raise invalid(f"{what} must be an object")
    for name in body:
        if name not in required and name not in optional:
            raise invalid(f"{what}: unknown field {name!r}")
    for name in required:
        if name not in body:
            raise invalid(f"{what}: missing field {name!r}")
    return body


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def integer(value, name: str, low: int | None = None, high: int | None = None) -> int:
    if not is_int(value):
        raise invalid(f"{name} must be an integer")
    if low is not None and value < low:
        raise invalid(f"{name} must be at least {low}")
    if high is not None and value > high:
        raise invalid(f"{name} must be at most {high}")
    return value


def day_of(body: dict) -> int:
    return integer(body["day"], "day", 0)


def text(value, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise invalid(f"{name} must be a non-empty string")
    return value


def ident(value, name: str) -> str:
    if not isinstance(value, str) or not ID_RE.fullmatch(value):
        raise invalid(f"{name} must match ^[A-Za-z0-9_.:-]{{1,64}}$")
    return value


def package_name(value, name: str = "package") -> str:
    if not isinstance(value, str) or not PACKAGE_RE.fullmatch(value):
        raise invalid(f"{name} must match ^[a-z0-9][a-z0-9-]{{0,63}}$")
    return value


def parse_version(value, ecosystem: str = "plain"):
    """The comparable tuple of a version of `ecosystem`, or None when it is not one."""
    return order(ecosystem, value)


def version_of(value, name: str = "version", ecosystem: str = "plain") -> tuple:
    parsed = order(ecosystem, value)
    if parsed is None:
        raise invalid(f"{name} must be a {ecosystem} version of at most {LONGEST} characters")
    return parsed


def ecosystem_of(body: dict) -> str:
    """A body's optional `ecosystem`: `plain` when absent (spec stage 2, "Ecosystems")."""
    value = body.get("ecosystem", "plain")
    if not is_ecosystem(value):
        raise invalid("ecosystem must be one of " + ", ".join(ECOSYSTEMS))
    return value


def criticality_of(value) -> int:
    return integer(value, "criticality", 1, 5)


def windows_of(value) -> list:
    if not isinstance(value, list) or not value:
        raise invalid("windows must be a non-empty list")
    for one in value:
        integer(one, "windows entry", 0, 6)
    if len(set(value)) != len(value):
        raise invalid("windows must be distinct")
    return list(value)


def ranges_of(value, ecosystem: str = "plain") -> list:
    """Validated ranges (spec §3, §7) in `ecosystem`, returned as given."""
    if not isinstance(value, list) or not 1 <= len(value) <= 10:
        raise invalid("ranges must hold 1 to 10 ranges")
    for one in value:
        fields(one, ("introduced", "fixed"), what="range")
        low = None if one["introduced"] is None else version_of(one["introduced"], "introduced",
                                                                   ecosystem)
        high = None if one["fixed"] is None else version_of(one["fixed"], "fixed", ecosystem)
        if low is not None and high is not None and not low < high:
            raise invalid("introduced must be older than fixed")
    return [{"introduced": r["introduced"], "fixed": r["fixed"]} for r in value]


MOST_REQUIRES = 10


def requires_of(value, ecosystem: str, own: str) -> list:
    """A release's validated `requires` (spec stage 3, "Requirements"), returned as given:
    up to 10 entries, each another package of the release's ecosystem, named at most once,
    with one range of its versions in that ecosystem's order."""
    if not isinstance(value, list) or len(value) > MOST_REQUIRES:
        raise invalid(f"requires must be a list of at most {MOST_REQUIRES} requirements")
    out, seen = [], set()
    for one in value:
        fields(one, ("package", "range"), what="requirement")
        package_name(one["package"], "requirement package")
        if one["package"] == own:
            raise invalid("a release cannot require its own package")
        if one["package"] in seen:
            raise invalid(f"requirement {one['package']} is named twice")
        seen.add(one["package"])
        (wanted,) = ranges_of([one["range"]], ecosystem)
        out.append({"package": one["package"], "range": wanted})
    return out


def compile_ranges(ranges: list, ecosystem: str = "plain") -> list:
    """Ranges as (low tuple or None, high tuple or None)."""
    return [(order(ecosystem, r["introduced"]) if r["introduced"] is not None else None,
             order(ecosystem, r["fixed"]) if r["fixed"] is not None else None) for r in ranges]


def inside(v: tuple, compiled: list) -> bool:
    for low, high in compiled:
        if (low is None or v >= low) and (high is None or v < high):
            return True
    return False


def fix_by(opened_day: int, severity: int) -> int:
    return opened_day + next(days for floor, days in BANDS if severity >= floor)


def weight(criticality: int, severity: int, exploited_day, day: int, due: int) -> int:
    exploited = exploited_day is not None and exploited_day <= day
    return criticality * severity * (EXPLOITED if exploited else 1) * (OVERDUE if day > due else 1)

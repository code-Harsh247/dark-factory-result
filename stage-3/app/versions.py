"""Ecosystems and their versions (spec stage 2, "Ecosystems" and "Versions").

`order(ecosystem, text)` gives the tuple a version sorts by within its ecosystem, or None when
the text is not one of its versions. Two versions are the same version when their tuples are
equal: tuple order is total, so "neither is older" is exactly equality.
"""
from __future__ import annotations

import functools
import re

ECOSYSTEMS = ("plain", "wren", "heron", "crane")
LONGEST = 64

_N = r"(?:0|[1-9][0-9]{0,8})"                                    # a number
_IDS = r"[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*"                       # dot-separated identifiers
_PLAIN = re.compile(rf"({_N})\.({_N})\.({_N})")
_WREN = re.compile(rf"({_N})\.({_N})\.({_N})(?:-({_IDS}))?(?:\+({_IDS}))?")
_HERON = re.compile(rf"(?:({_N})!)?({_N}(?:\.{_N}){{0,4}})(?:(a|b|rc)({_N})|\.(post|dev)({_N}))?")
_CRANE = re.compile(rf"(?:({_N}):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?")
_LONG_DIGITS = re.compile(r"[0-9]{10}")
_RUNS = re.compile(r"([^0-9]*)([0-9]*)")
_SUFFIX_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, None: 4, "post": 5}


def _plain(text: str):
    found = _PLAIN.fullmatch(text)
    return None if found is None else tuple(int(n) for n in found.groups())


def _wren(text: str):
    found = _WREN.fullmatch(text)
    if found is None:
        return None
    core = (int(found[1]), int(found[2]), int(found[3]))
    if found[4] is None:
        return core, 1, ()
    identifiers = []
    for identifier in found[4].split("."):
        if identifier.isdigit():
            if not re.fullmatch(_N, identifier):
                return None                 # a numeric identifier must be a number
            identifiers.append((1, int(identifier)))
        else:
            identifiers.append((0, identifier))
    return core, 0, tuple(identifiers)


def _heron(text: str):
    found = _HERON.fullmatch(text)
    if found is None:
        return None
    epoch, release, pre, pre_n, other, other_n = found.groups()
    numbers = [int(n) for n in release.split(".")]
    while numbers and numbers[-1] == 0:     # the shorter release is taken as followed by zeros
        numbers.pop()
    kind, n = (pre, pre_n) if pre else (other, other_n)
    return int(epoch or 0), tuple(numbers), _SUFFIX_RANK[kind], int(n or 0)


def _weight(char: str) -> int:
    """`~` < the end of a run (0) < letters < `.` < `+`."""
    if char == "~":
        return -1
    if char == ".":
        return 300
    if char == "+":
        return 301
    return ord(char)


_END = ((0,), 0)                        # what a part that has run out compares as


def _part(text: str) -> tuple:
    runs = [((*map(_weight, letters), 0), int(digits or 0))
            for letters, digits in _RUNS.findall(text) if letters or digits]
    return (*runs, _END)


def _crane(text: str):
    found = _CRANE.fullmatch(text)
    if found is None or _LONG_DIGITS.search(text):
        return None
    epoch, upstream, revision = found.groups()
    return int(epoch or 0), _part(upstream), _part(revision or "0")


_ORDERS = {"plain": _plain, "wren": _wren, "heron": _heron, "crane": _crane}


def order(ecosystem, text):
    """The sort tuple of `text` as a version of `ecosystem`, or None when it is not one.
    Anything that is not a string, a list from a JSON body for one, is not a version."""
    if not isinstance(ecosystem, str) or not isinstance(text, str) or len(text) > LONGEST \
            or not text.isascii():
        return None
    return _order(ecosystem, text)


@functools.lru_cache(maxsize=1 << 16)
def _order(ecosystem: str, text: str):
    parse = _ORDERS.get(ecosystem)
    return None if parse is None else parse(text)


def is_ecosystem(value) -> bool:
    return isinstance(value, str) and value in _ORDERS


def key_of(ecosystem: str, package: str) -> str:
    """The state's name for a package in its ecosystem."""
    return f"{ecosystem}/{package}"


def split_key(key: str) -> tuple:
    ecosystem, _, package = key.partition("/")
    return ecosystem, package

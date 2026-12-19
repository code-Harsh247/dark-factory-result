#!/usr/bin/env python3
"""The acceptance gate: the only path by which a stage's work is accepted and merged.

It accepts a commit only when all of these hold:
  - a verifier verdict card says PASS and a falsifier verdict card says APPROVED,
  - both cards are well formed (see protocol/handoff-card.md) and name the same stage
    and the same full commit hash, which is the commit given on the command line,
  - the commit exists and is the head of the stage branch (any newer commit voids
    every verdict on older ones),
  - the repository's working tree is clean, ignoring the card folder,
  - the stage has no acceptance record for a different commit,
  - both cards name the same CHECKS_COMMIT, which is the head of stage-<N>/verify and adds
    only files under acceptance/stage-<N>/, and the commit adds only files under stage-<N>/
    (no embedded repositories or symbolic links).

On accept it merges the checks commit the verifier named (which may only change
acceptance/stage-<N>/) and the accepted commit into the target branch without squashing or
rebasing, writes <cards>/stage-<N>/ACCEPTED.md, commits the whole stage card folder,
prints the record and exits 0.
Running it again for an already accepted commit changes nothing and exits 0.
On reject it writes nothing, prints the reason and exits 1. Usage errors exit 2.

It never posts to the room: the coordinator pastes the record or the reason.

Usage:
  python gate/gate.py --repo PATH --cards DIR --stage N --commit HASH \\
      --branch STAGE_BRANCH --into TARGET_BRANCH --verifier CARD --falsifier CARD \\
      [--checks-branch stage-<N>/verify]
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HASH = re.compile(r"^[0-9a-f]{40}$")
KEY_LINE = re.compile(r"^([A-Z][A-Z_]*):[ \t]?(.*)$")
LIST_KEYS = {"COMMANDS", "FINDINGS", "FILES", "CHECKS"}
REQUIRED = ("CARD", "SEAT", "STAGE", "COMMIT", "VERDICT", "COMMANDS")
POSITIVE = {"verifier": "PASS", "falsifier": "APPROVED"}
ALLOWED = {"verifier": {"PASS", "FAIL"}, "falsifier": {"APPROVED", "REJECTED"}}


class Rejected(Exception):
    """The commit is not accepted; the message says why."""


def parse_card(text: str) -> dict:
    """KEY: value lines; list keys collect the `- ` lines under them. Anything after a
    TASK: line is the pasted task and is kept whole."""
    card: dict = {}
    current = None
    lines = text.replace("\r\n", "\n").split("\n")
    for i, line in enumerate(lines):
        if line.startswith("TASK:"):
            card["TASK"] = "\n".join([line[5:].strip()] + lines[i + 1:]).strip()
            break
        if not line.strip() or line.startswith("```"):
            continue  # a card pasted with its code fence is still the same card
        if line.startswith("- ") and current in LIST_KEYS:
            card[current].append(line[2:].strip())
            continue
        found = KEY_LINE.match(line)
        if not found:
            raise ValueError(f"line {i + 1} is not `KEY: value`: {line!r}")
        key, value = found.group(1), found.group(2).strip()
        if key in card:
            raise ValueError(f"{key} appears twice")
        if key in LIST_KEYS:
            if value:
                raise ValueError(f"{key} takes `- ` items on the lines below it")
            card[key] = []
        else:
            card[key] = value
        current = key
    return card


def read_verdict(path: Path, seat: str) -> dict:
    if not path.is_file():
        raise Rejected(f"{seat} verdict card not found: {path}")
    try:
        card = parse_card(path.read_text(encoding="utf-8-sig"))
    except ValueError as err:
        raise Rejected(f"{seat} card is malformed: {err}") from None
    missing = [key for key in REQUIRED if not card.get(key)]
    if missing:
        raise Rejected(f"{seat} card is malformed: missing {', '.join(missing)}")
    card["SEAT"] = card["SEAT"].strip().lower()
    card["VERDICT"] = card["VERDICT"].strip().upper()
    if card["CARD"] != "verdict":
        raise Rejected(f"{seat} card is a `{card['CARD']}` card, not a verdict")
    if card["SEAT"] != seat:
        raise Rejected(f"card given as the {seat}'s was written by `{card['SEAT']}`")
    if card["VERDICT"] not in ALLOWED[seat]:
        raise Rejected(f"{seat} card is malformed: VERDICT `{card['VERDICT']}` is not one of "
                       f"{', '.join(sorted(ALLOWED[seat]))}")
    if not HASH.match(card["COMMIT"]):
        raise Rejected(f"{seat} card is malformed: COMMIT must be a full 40-character hash")
    if card["VERDICT"] != POSITIVE[seat]:
        raise Rejected(f"{seat} says {card['VERDICT']} on {card['COMMIT'][:12]}")
    if not HASH.match(card.get("CHECKS_COMMIT", "")):
        raise Rejected(f"{seat} card is malformed: a positive verdict needs CHECKS_COMMIT, the full "
                       f"hash of the head of the acceptance checks branch it ran against")
    return card


def git(repo: Path, *args: str, check: bool = True) -> str:
    done = subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=off", *args], capture_output=True, text=True)
    if check and done.returncode != 0:
        detail = " ".join((done.stderr + done.stdout).split())
        raise Rejected(f"git {' '.join(args)} failed: {detail}")
    return done.stdout.rstrip() if done.returncode == 0 else ""


def record_commit(repo: Path, relative_record: str) -> tuple[str | None, str]:
    """The commit named by the record committed at HEAD (a file in the working tree
    is not an acceptance). Returns (commit or None, record text)."""
    done = subprocess.run(["git", "-C", str(repo), "show", f"HEAD:{relative_record}"],
                          capture_output=True, text=True)
    if done.returncode != 0:
        return None, ""
    try:
        return parse_card(done.stdout).get("COMMIT"), done.stdout
    except ValueError:
        raise Rejected(f"the committed acceptance record is unreadable: {relative_record}") from None


def is_ancestor(repo: Path, commit: str, of: str = "HEAD") -> bool:
    return subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, of],
                          capture_output=True).returncode == 0


def special_files(repo: Path, start: str, target: str) -> list[str]:
    """Paths added as an embedded repository (mode 160000) or a symbolic link (120000)."""
    found = []
    for line in git(repo, "diff", "--raw", "--no-renames", f"{start}...{target}").splitlines():
        meta, _, path = line.partition("\t")
        if meta.split()[1] in ("160000", "120000"):
            found.append(path)
    return found


def changed_paths(repo: Path, start: str, target: str) -> list[str]:
    return git(repo, "diff", "--no-renames", "--name-only", f"{start}...{target}").splitlines()


def accept(repo: Path, cards: str, stage: str, commit: str, branch: str, into: str,
           verifier: Path, falsifier: Path, checks_branch: str | None = None,
           now: datetime | None = None) -> tuple[str, bool]:
    """Returns (record text, newly accepted). Raises Rejected."""
    if not HASH.match(commit):
        raise Rejected("--commit must be a full 40-character hash")
    checks_branch = checks_branch or f"stage-{stage}/verify"
    root = repo.resolve()
    cards = Path(os.path.normpath(cards))
    if cards.is_absolute():
        try:
            cards = cards.resolve().relative_to(root)
        except ValueError:
            raise Rejected(f"the card folder {cards} is not inside the repository") from None
    cards_rel = cards.as_posix()

    v = read_verdict(verifier, "verifier")
    f = read_verdict(falsifier, "falsifier")
    for seat, card in (("verifier", v), ("falsifier", f)):
        if card["STAGE"] != stage:
            raise Rejected(f"{seat} card is for stage {card['STAGE']}, not stage {stage}")
    if v["COMMIT"] != f["COMMIT"]:
        raise Rejected(f"the cards name different commits: verifier {v['COMMIT'][:12]}, "
                       f"falsifier {f['COMMIT'][:12]}")
    if v["COMMIT"] != commit:
        raise Rejected(f"the cards name {v['COMMIT'][:12]}, not the commit given ({commit[:12]})")
    if v["CHECKS_COMMIT"] != f["CHECKS_COMMIT"]:
        raise Rejected(f"the cards ran different checks: verifier {v['CHECKS_COMMIT'][:12]}, "
                       f"falsifier {f['CHECKS_COMMIT'][:12]}")
    checks = v["CHECKS_COMMIT"]

    stage_dir = (root / cards / f"stage-{stage}").resolve()
    relative = {}
    for seat, path in (("verifier", verifier), ("falsifier", falsifier)):
        if not path.resolve().is_relative_to(stage_dir):
            raise Rejected(f"the {seat} card must be saved under {cards_rel}/stage-{stage}/ in the "
                           f"repository, so that it is committed with the record")
        relative[seat] = path.resolve().relative_to(root).as_posix()
    stage_rel = stage_dir.relative_to(root).as_posix()
    record_rel = f"{stage_rel}/ACCEPTED.md"
    record_path = root / record_rel

    already, text = record_commit(repo, record_rel)
    if already == commit:
        return text, False
    if already:
        raise Rejected(f"stage {stage} is already accepted at {already[:12]}; an accepted "
                       f"deliverable does not change")

    if git(repo, "cat-file", "-t", commit, check=False) != "commit":
        raise Rejected(f"commit {commit[:12]} does not exist in {repo}")
    head = git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
    if not head:
        raise Rejected(f"stage branch `{branch}` does not exist")
    if head != commit:
        raise Rejected(f"{commit[:12]} is not the head of `{branch}` (head is {head[:12]}); "
                       f"a newer commit voids every verdict on older ones")
    checks_head = git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{checks_branch}", check=False)
    if not checks_head:
        raise Rejected(f"checks branch `{checks_branch}` does not exist")
    if checks_head != checks:
        raise Rejected(f"the cards ran checks {checks[:12]}, but the head of `{checks_branch}` is "
                       f"{checks_head[:12]}; a newer checks commit voids both verdicts")
    if git(repo, "symbolic-ref", "--short", "HEAD", check=False) != into:
        raise Rejected(f"the repository must have `{into}` checked out to merge into it")

    dirty = []
    for line in git(repo, "status", "--porcelain", "--untracked-files=all").splitlines():
        in_cards = line[3:].strip('"').startswith(cards_rel + "/")
        if line[0] not in " ?" or not in_cards:
            dirty.append(line)
    if dirty:
        raise Rejected("the working tree is not clean (staged changes, or changes outside the card "
                       "folder): " + "; ".join(dirty[:5]))

    start = git(repo, "rev-parse", "--verify", "HEAD")
    outside = [p for p in changed_paths(repo, start, commit) if not p.startswith(f"stage-{stage}/")]
    if outside:
        raise Rejected(f"commit {commit[:12]} changes files outside stage-{stage}/: "
                       f"{', '.join(outside[:5])}")
    nested = special_files(repo, start, commit)
    if nested:
        raise Rejected(f"commit {commit[:12]} adds an embedded repository or a symbolic link, which "
                       f"a clone would not carry: {', '.join(nested[:5])}")
    touched = changed_paths(repo, start, checks)
    bad = [p for p in touched if not p.startswith(f"acceptance/stage-{stage}/")]
    if bad:
        raise Rejected(f"checks commit {checks[:12]} changes files outside acceptance/stage-{stage}/: "
                       f"{', '.join(bad[:5])}")
    if not git(repo, "ls-tree", "-r", "--name-only", checks, "--", f"acceptance/stage-{stage}/"):
        raise Rejected(f"checks commit {checks[:12]} holds no acceptance checks under "
                       f"acceptance/stage-{stage}/")

    when = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    open_findings = (v.get("FINDINGS") or []) + (f.get("FINDINGS") or [])
    record = "\n".join([
        "CARD: acceptance",
        "SEAT: gate",
        f"STAGE: {stage}",
        f"COMMIT: {commit}",
        f"CHECKS_COMMIT: {checks}",
        f"VERIFIER: {relative['verifier']}",
        f"FALSIFIER: {relative['falsifier']}",
        "CHECKS:",
        "- verdicts name the same commit and the same checks: yes",
        f"- commit is head of {branch}, checks are head of {checks_branch}: yes",
        f"- commit changes only stage-{stage}/, checks change only acceptance/: yes",
        "- working tree clean: yes",
        f"- commit and checks merged into {into} without squash: yes",
        "OPEN: " + ("; ".join(open_findings) if open_findings else "none"),
        "MERGE: gate",
        f"AT: {when}",
    ]) + "\n"

    try:
        for label, target in (("acceptance checks", checks), (f"stage {stage}", commit)):
            if is_ancestor(repo, target):
                continue  # a run that was cut short already merged it
            git(repo, "merge", "--no-ff", "--no-edit", "-m",
                f"gate: merge {label} at {target[:12]}", target)
        record_path.parent.mkdir(parents=True, exist_ok=True)
        record_path.write_text(record, encoding="utf-8", newline="\n")
        git(repo, "add", "--", stage_rel)
        git(repo, "commit", "-q", "-m", f"gate: accept stage {stage} at {commit[:12]}")
    except (Rejected, OSError) as err:
        git(repo, "merge", "--abort", check=False)
        git(repo, "reset", "-q", "--", cards_rel, check=False)   # unstage cards, keep their content
        git(repo, "reset", "-q", "--merge", start, check=False)
        record_path.unlink(missing_ok=True)
        raise Rejected(f"`{into}` could not take the merge, so nothing changed: {err}") from None
    return record, True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--cards", required=True, help="card folder, relative to the repo")
    parser.add_argument("--stage", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--branch", required=True, help="the stage branch the commit must head")
    parser.add_argument("--into", required=True, help="the branch accepted work is merged into")
    parser.add_argument("--verifier", type=Path, required=True)
    parser.add_argument("--falsifier", type=Path, required=True)
    parser.add_argument("--checks-branch", help="default: stage-<N>/verify")
    args = parser.parse_args(argv)
    try:
        record, new = accept(args.repo.resolve(), args.cards, args.stage, args.commit.lower(),
                             args.branch, args.into, args.verifier, args.falsifier,
                             args.checks_branch)
    except Rejected as err:
        print(f"REJECTED: stage {args.stage} at {args.commit[:12]}: {err}")
        return 1
    if not new:
        print(f"already accepted; no change\n{record}", end="")
    else:
        print(record, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())

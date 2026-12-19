"""Durable state (spec §2): a snapshot written on reset and import, and a journal of every
keyed request since, each line flushed and fsynced before its response is sent.

A snapshot carries a generation; journal lines carry the generation they belong to, so a
crash between writing a snapshot and emptying the journal never replays stale lines.
"""
from __future__ import annotations

import json
import os
import uuid


class Store:
    def __init__(self, folder: str, sync: bool = True):
        self.folder = folder
        self.sync = sync
        os.makedirs(folder, exist_ok=True)
        self.snapshot_path = os.path.join(folder, "snapshot.json")
        self.journal_path = os.path.join(folder, "journal.log")
        self.generation = None
        self.journal = None

    def _fsync_dir(self) -> None:
        try:
            fd = os.open(self.folder, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(fd)
        except OSError:
            pass
        finally:
            os.close(fd)

    def load(self, service) -> None:
        """Restore `service` from disk, replaying the journal on the snapshot."""
        if os.path.exists(self.snapshot_path):
            with open(self.snapshot_path, encoding="utf-8") as handle:
                saved = json.load(handle)
            self.generation = saved["generation"]
            service.replace(saved["state"])
            if os.path.exists(self.journal_path):
                with open(self.journal_path, encoding="utf-8") as handle:
                    for line in handle:
                        if not line.endswith("\n"):
                            break           # a line cut short by a kill was never answered
                        entry = json.loads(line)
                        if entry.get("g") == self.generation:
                            service.replay(entry)
        else:
            self.snapshot(service.state)
            return
        self.journal = open(self.journal_path, "a", encoding="utf-8")  # pylint: disable=consider-using-with

    def snapshot(self, state: dict) -> None:
        generation = uuid.uuid4().hex
        partial = self.snapshot_path + ".partial"
        with open(partial, "w", encoding="utf-8") as handle:
            json.dump({"generation": generation, "state": state}, handle,
                      separators=(",", ":"))
            handle.flush()
            if self.sync:
                os.fsync(handle.fileno())
        os.replace(partial, self.snapshot_path)
        if self.sync:
            self._fsync_dir()
        self.generation = generation
        if self.journal is not None:
            self.journal.close()
        self.journal = open(self.journal_path, "w", encoding="utf-8")  # pylint: disable=consider-using-with
        self.journal.flush()
        if self.sync:
            os.fsync(self.journal.fileno())

    def append(self, entry: dict) -> None:
        self.journal.write(json.dumps({"g": self.generation, **entry},
                                      separators=(",", ":")) + "\n")
        self.journal.flush()
        if self.sync:
            os.fsync(self.journal.fileno())

from __future__ import annotations

import json
import os
import re
import uuid
from typing import TYPE_CHECKING, Any, Dict

from memorymesh.core.models import Decision, Memory, iso, parse_iso
from memorymesh.core.params import Params
from memorymesh.core.trust import SourceRegistry

if TYPE_CHECKING:
    from memorymesh.core.engine.mesh import MemoryMesh


class PersistenceMixin:
    """Serialisation and atomic JSON persistence."""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "memories": [m.to_dict() for m in self.memories.values()],
            "edges": self.edges,
            "decisions": [d.to_dict() for d in self.decisions],
            "entities": self.entities,
            "aliases": self.aliases,
            "sources": self.sources.to_dict(),
            "sim_now": iso(self._sim_now),
            "n_mem": self._n_mem,
            "n_dec": self._n_dec,
            "clock": self.clock,
            "params": self.p.to_dict(),
            "vol_changes": self._vol_changes,
            "vol_exposure": self._vol_exposure,
            "values": {k: sorted(v) for k, v in self._values.items()},
            "entity_merges": self.entity_merges,
            "trace": self.trace,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> MemoryMesh:
        mesh = cls(
            sources=SourceRegistry.from_list(d.get("sources", [])),
            clock=d.get("clock", "data"),
            params=Params.from_dict(d.get("params")),
        )
        mesh.memories = {m["id"]: Memory.from_dict(m) for m in d["memories"]}
        mesh.edges, mesh.entities, mesh.aliases = d["edges"], d["entities"], d.get("aliases", {})
        mesh.decisions = [Decision.from_dict(x) for x in d["decisions"]]
        mesh._sim_now, mesh._n_mem, mesh._n_dec = parse_iso(d.get("sim_now")), d["n_mem"], d["n_dec"]
        mesh.entity_merges, mesh.trace = d.get("entity_merges", []), d.get("trace", [])
        for key in mesh.entities:
            mesh._bucket(key)
        mesh._reindex()
        mesh._vol_changes, mesh._vol_exposure = d.get("vol_changes", {}), d.get("vol_exposure", {})
        mesh._values = {k: set(v) for k, v in d.get("values", {}).items()}
        for key, ids in mesh._by_slot.items():
            ts = [e.observed_at for i in ids for e in mesh.memories[i].evidence]
            if ts:
                mesh._seen[key] = [min(ts), max(ts)]
        for dec in mesh.decisions:
            mesh._counts[dec.action] = mesh._counts.get(dec.action, 0) + 1
        return mesh

    def save(self, path: str) -> None:
        tmp = path + ".tmp"  # atomic: a crash mid-write never corrupts the store
        with open(tmp, "w", encoding="utf-8") as f:
            # "rev" is written FIRST so other processes can detect a new save by reading a few bytes (see peek_rev)
            json.dump({"rev": uuid.uuid4().hex, **self.to_dict()}, f, separators=(",", ":"))
        os.replace(tmp, path)

    @classmethod
    def load(cls, path: str) -> MemoryMesh:
        with open(path, encoding="utf-8") as f:
            return cls.from_dict(json.load(f))


_REV = re.compile(rb'^\s*\{\s*"rev"\s*:\s*"([0-9a-f]+)"')


def peek_rev(path: str):
    """Revision token of the saved state, read from the first bytes only. Unlike a file timestamp it cannot
    collide when two processes save within the filesystem's timestamp granularity. None if absent."""
    try:
        with open(path, "rb") as f:
            m = _REV.match(f.read(96))
    except OSError:
        return None
    return m.group(1).decode() if m else None

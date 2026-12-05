"""MeshService: owns every live MemoryMesh (one per namespace): thread-safety, persistence, demo cursor.

A *namespace* is an isolated memory: one per user, agent or project (`user:alice`, `agent-7`). Entities, memories, sources
and history never leak between namespaces. `default` keeps the original single-file location, so existing data is
untouched.
"""

from __future__ import annotations

import re
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote, unquote

from memorymesh.api.config import Settings
from memorymesh.core.engine import MemoryMesh
from memorymesh.core.engine.persistence import peek_rev
from memorymesh.demo.chaos import generate
from memorymesh.demo.story import DEMO, SOURCES
from memorymesh.query import ask, build_context, compare, counterfactual, explain, find_entities
from memorymesh.query.intent import is_question

DEFAULT_NS = "default"
NS_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:@-]{0,63}$"
_NS = re.compile(NS_PATTERN)
MAX_NAMESPACES = 200


def valid_namespace(name: str) -> str:
    name = name or DEFAULT_NS
    if not _NS.match(name):
        raise ValueError(
            "namespace must be 1-64 characters: letters, digits and . _ : @ -, starting with a letter or digit"
        )
    return name


class Space:
    """One namespace's live state."""

    def __init__(self, name: str, path: Path):
        self.name, self.path = name, path
        self.mesh: MemoryMesh
        self.rev: Optional[str] = None
        self.dirty = False
        self.demo_idx = 0


class MeshService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.RLock()
        self._timer: Optional[threading.Timer] = None
        self._spaces: Dict[str, Space] = {}
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        self._space(DEFAULT_NS)

    # ----------------------------------------------------------------- namespaces
    def _path(self, ns: str) -> Path:
        if ns == DEFAULT_NS:
            return self.settings.state_file
        return self.settings.data_dir / "spaces" / (quote(ns, safe="") + ".json")

    def _space(self, ns: Optional[str]) -> Space:
        ns = valid_namespace(ns or DEFAULT_NS)
        sp = self._spaces.get(ns)
        if sp is None:
            if len(self._spaces) >= MAX_NAMESPACES:
                raise ValueError(f"too many namespaces (limit {MAX_NAMESPACES})")
            sp = Space(ns, self._path(ns))
            if sp.path.exists():
                sp.mesh = MemoryMesh.load(str(sp.path))
            else:
                sp.mesh, sp.demo_idx = self._fresh(), 0
            sp.rev = peek_rev(str(sp.path))
            self._spaces[ns] = sp
        return sp

    def _fresh(self) -> MemoryMesh:
        mesh = MemoryMesh()
        for name, trust, kind in SOURCES:
            mesh.sources.register(name, trust, kind)
        return mesh

    def namespaces(self) -> List[Dict[str, Any]]:
        """All namespaces that exist on disk or in memory, with their sizes."""
        with self._lock:
            names = {DEFAULT_NS} | set(self._spaces)
            spaces_dir = self.settings.data_dir / "spaces"
            if spaces_dir.exists():
                names |= {unquote(p.stem) for p in spaces_dir.glob("*.json")}
            out = []
            for name in sorted(names, key=lambda n: (n != DEFAULT_NS, n)):
                try:
                    sp = self._space(name)
                except ValueError:
                    continue
                self._sync(sp)
                out.append({"name": name, "memories": len(sp.mesh.memories), "decisions": len(sp.mesh.decisions)})
            return out

    def create_namespace(self, name: str) -> Dict[str, Any]:
        with self._lock:
            ns = valid_namespace(name)
            existed = ns in {n["name"] for n in self.namespaces()}
            sp = self._space(ns)
            if not existed:  # materialise it so it appears in listings and survives a restart
                self._save(sp)
            return {"name": ns, "created": not existed, "memories": len(sp.mesh.memories)}

    # ----------------------------------------------------------------- lifecycle
    def _sync(self, sp: Space) -> None:
        """Pick up changes another process (e.g. an AI agent's MCP server) saved to this namespace's file.
        Skipped while we hold unsaved changes of our own; in that rare conflict our next save wins."""
        rev = peek_rev(str(sp.path))
        if rev and rev != sp.rev and not sp.dirty:
            sp.mesh = MemoryMesh.load(str(sp.path))
            sp.rev = rev

    @contextmanager
    def _synced(self, ns: Optional[str] = None):
        with self._lock:
            sp = self._space(ns)
            self._sync(sp)
            yield sp

    @contextmanager
    def locked(self, ns: Optional[str] = None):
        with self._synced(ns) as sp:
            yield sp.mesh

    def _save(self, sp: Space) -> None:
        sp.path.parent.mkdir(parents=True, exist_ok=True)
        sp.mesh.save(str(sp.path))
        sp.rev = peek_rev(str(sp.path))
        sp.dirty = False

    def save_soon(self, ns: Optional[str] = None) -> None:
        """Debounced: bursts of writes (autoplay, chaos, time-lapse) coalesce into one atomic write per namespace."""
        with self._lock:
            self._space(ns).dirty = True
            if self.settings.save_debounce_s <= 0:  # agent processes persist every write immediately
                self.flush()
                return
            if self._timer is None:
                self._timer = threading.Timer(self.settings.save_debounce_s, self.flush)
                self._timer.daemon = True
                self._timer.start()

    def flush(self) -> None:
        with self._lock:
            self._timer = None
            for sp in self._spaces.values():
                if sp.dirty:
                    self._save(sp)

    def reset(self, ns: Optional[str] = None) -> None:
        with self._synced(ns) as sp:
            sp.mesh, sp.demo_idx = self._fresh(), 0
            self.save_soon(sp.name)

    # ----------------------------------------------------------------- reads
    def state(self, ns: Optional[str] = None) -> Dict[str, Any]:
        with self._synced(ns) as sp:
            snap = sp.mesh.snapshot()
            nxt = DEMO[sp.demo_idx]["title"] if sp.demo_idx < len(DEMO) else None
            snap["demo"] = {"index": sp.demo_idx, "total": len(DEMO), "next": nxt}
            snap["namespace"] = sp.name
            return snap

    def ask(self, question: str, context=None, as_of=None, ns: Optional[str] = None) -> Dict[str, Any]:
        with self.locked(ns) as mesh:
            return ask(mesh, question, context or None, as_of or None)

    def explain(self, memory_id: str, ns: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self.locked(ns) as mesh:
            return explain(mesh, memory_id) if memory_id in mesh.memories else None

    def context(self, question, entity, max_tokens, as_of, ns: Optional[str] = None) -> Dict[str, Any]:
        with self.locked(ns) as mesh:
            return build_context(mesh, question or None, entity or None, max_tokens, as_of or None)

    def counterfactual(self, memory_id: str, ns: Optional[str] = None) -> Dict[str, Any]:
        with self.locked(ns) as mesh:
            return counterfactual(mesh, memory_id)

    def compare(self, as_of: Optional[str] = None, ns: Optional[str] = None) -> Dict[str, Any]:
        with self.locked(ns) as mesh:
            return compare(mesh, as_of or None)

    def replay_index(self, ns: Optional[str] = None) -> Dict[str, Any]:
        with self.locked(ns) as mesh:
            return mesh.replay_index()

    def replay(self, step: int, ns: Optional[str] = None) -> Dict[str, Any]:
        with self.locked(ns) as mesh:
            return mesh.replay_state(step)

    def find(self, query: str, k: int = 3, ns: Optional[str] = None) -> Dict[str, Any]:
        with self.locked(ns) as mesh:
            return {"query": query, "matches": find_entities(mesh, query, k)}

    # ----------------------------------------------------------------- entities & aliases
    def aliases(self, ns: Optional[str] = None) -> Dict[str, Any]:
        with self.locked(ns) as mesh:
            by_target: Dict[str, List[str]] = {}
            for alias, target in mesh.aliases.items():
                by_target.setdefault(target, []).append(alias)
            entities = [
                {"key": k, "name": name, "aliases": sorted(by_target.get(k, [])), "memories": len(mesh.memories_of(k))}
                for k, name in mesh.entities.items()
            ]
            return {
                "entities": entities,
                "suggestions": mesh.suggest_aliases(),
                "auto_merges": mesh.entity_merges[-20:],
            }

    def add_alias(self, alias: str, target: str, ns: Optional[str] = None) -> Dict[str, Any]:
        with self.locked(ns) as mesh:
            out = mesh.add_alias(alias, target)
            self.save_soon(ns)
            return {"ok": True, "alias": alias, "target": mesh.display(mesh._resolve(target)), **out}

    # ----------------------------------------------------------------- writes
    def ingest(
        self, text: str, source: Optional[str], observed_at: Optional[str], context, ns: Optional[str] = None
    ) -> List[dict]:
        with self.locked(ns) as mesh:
            decisions = mesh.ingest(text, source or "unknown", observed_at or None, context or None)
            self.save_soon(ns)
            return [d.to_dict() for d in decisions]

    def preview(
        self, text: str, source: Optional[str], observed_at: Optional[str], context, ns: Optional[str] = None
    ) -> Dict[str, Any]:
        if not text.strip():
            return {"kind": "empty", "decisions": []}
        if is_question(text):
            return {"kind": "ask", "decisions": []}
        with self.locked(ns) as mesh:
            decisions = mesh.preview(text, source or "unknown", observed_at or None, context or None)
        return {"kind": "tell", "decisions": [d.to_dict() for d in decisions]}

    def talk(self, text: str, source, observed_at, context, as_of, ns: Optional[str] = None) -> Dict[str, Any]:
        if is_question(text):
            return {"kind": "ask", "result": self.ask(text, context, as_of, ns=ns)}
        return {"kind": "tell", "decisions": self.ingest(text, source, observed_at, context, ns=ns)}

    def chaos(self, n: int, seed: Optional[int], ns: Optional[str] = None) -> List[Dict[str, Any]]:
        with self.locked(ns) as mesh:
            items = generate(mesh, n, seed)
            self.save_soon(ns)
            return items

    def review(self, memory_id: str, keep: bool, ns: Optional[str] = None) -> None:
        with self.locked(ns) as mesh:
            mesh.resolve_review(memory_id, keep)
            self.save_soon(ns)

    def advance(self, days: float, ns: Optional[str] = None) -> str:
        with self.locked(ns) as mesh:
            mesh.advance(days)
            self.save_soon(ns)
            return mesh.now().isoformat()

    def register_source(self, name: str, trust: float, kind: str, ns: Optional[str] = None) -> None:
        with self.locked(ns) as mesh:
            mesh.sources.register(name, trust, kind)
            self.save_soon(ns)

    # ----------------------------------------------------------------- guided demo
    def _demo_step(self, sp: Space) -> Dict[str, Any]:
        if sp.demo_idx >= len(DEMO):
            return {"done": True, "decisions": []}
        step = DEMO[sp.demo_idx]
        sp.demo_idx += 1
        if step.get("advance"):
            sp.mesh.advance(step["advance"])
            return {"title": step["title"], "note": step["note"], "decisions": []}
        decisions = sp.mesh.ingest(step["text"], step["source"], step["at"])
        return {"title": step["title"], "note": step["note"], "decisions": [d.to_dict() for d in decisions]}

    def demo_next(self, ns: Optional[str] = None) -> Dict[str, Any]:
        with self._synced(ns) as sp:
            out = self._demo_step(sp)
            self.save_soon(sp.name)
            return out

    def demo_all(self, ns: Optional[str] = None) -> Dict[str, Any]:
        with self._synced(ns) as sp:
            steps = []
            while sp.demo_idx < len(DEMO):
                steps.append(self._demo_step(sp))
            self.save_soon(sp.name)
            return {"steps": steps}

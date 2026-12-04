"""MeshService: the single owner of the live MemoryMesh (thread-safety, persistence, demo cursor)."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

from memorymesh.api.config import Settings
from memorymesh.core.engine import MemoryMesh
from memorymesh.demo.chaos import generate
from memorymesh.demo.story import DEMO, SOURCES
from memorymesh.query import ask, build_context, counterfactual, explain
from memorymesh.query.intent import is_question


class MeshService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.RLock()
        self._dirty = False
        self._timer: Optional[threading.Timer] = None
        self.demo_idx = 0
        self._mtime = 0
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        path = settings.state_file
        self.mesh = MemoryMesh.load(str(path)) if path.exists() else self._fresh()
        self._mtime = self._file_mtime()

    # ----------------------------------------------------------------- lifecycle
    @contextmanager
    def locked(self):
        with self._synced():
            yield self.mesh

    def _file_mtime(self) -> int:
        try:
            return self.settings.state_file.stat().st_mtime_ns
        except OSError:
            return 0

    def _sync(self) -> None:
        """Pick up changes another process (e.g. an AI agent's MCP server) saved to the shared state file.
        Skipped while we hold unsaved changes of our own; in that rare conflict our next save wins."""
        mtime = self._file_mtime()
        if mtime and mtime != self._mtime and not self._dirty:
            self.mesh = MemoryMesh.load(str(self.settings.state_file))
            self._mtime = mtime

    @contextmanager
    def _synced(self):
        with self._lock:
            self._sync()
            yield

    def _fresh(self) -> MemoryMesh:
        mesh = MemoryMesh()
        for name, trust, kind in SOURCES:
            mesh.sources.register(name, trust, kind)
        self.demo_idx = 0
        return mesh

    def save_soon(self) -> None:
        """Debounced: bursts of writes (autoplay, chaos, time-lapse) coalesce into one atomic file write."""
        self._dirty = True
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
            if self._dirty:
                self._dirty = False
                self.mesh.save(str(self.settings.state_file))
                self._mtime = self._file_mtime()

    def reset(self) -> None:
        with self._lock:
            self.mesh = self._fresh()
            self.save_soon()

    # ----------------------------------------------------------------- reads
    def state(self) -> Dict[str, Any]:
        with self._synced():
            snap = self.mesh.snapshot()
            nxt = DEMO[self.demo_idx]["title"] if self.demo_idx < len(DEMO) else None
            snap["demo"] = {"index": self.demo_idx, "total": len(DEMO), "next": nxt}
            return snap

    def ask(self, question: str, context=None, as_of=None) -> Dict[str, Any]:
        with self._synced():
            return ask(self.mesh, question, context or None, as_of or None)

    def explain(self, memory_id: str) -> Optional[Dict[str, Any]]:
        with self._synced():
            return explain(self.mesh, memory_id) if memory_id in self.mesh.memories else None

    def context(self, question, entity, max_tokens, as_of) -> Dict[str, Any]:
        with self._synced():
            return build_context(self.mesh, question or None, entity or None, max_tokens, as_of or None)

    def counterfactual(self, memory_id: str) -> Dict[str, Any]:
        with self._synced():
            return counterfactual(self.mesh, memory_id)

    # ----------------------------------------------------------------- writes
    def ingest(self, text: str, source: Optional[str], observed_at: Optional[str], context) -> List[dict]:
        with self._synced():
            decisions = self.mesh.ingest(text, source or "unknown", observed_at or None, context or None)
            self.save_soon()
            return [d.to_dict() for d in decisions]

    def preview(self, text: str, source: Optional[str], observed_at: Optional[str], context) -> Dict[str, Any]:
        if not text.strip():
            return {"kind": "empty", "decisions": []}
        if is_question(text):
            return {"kind": "ask", "decisions": []}
        with self._synced():
            decisions = self.mesh.preview(text, source or "unknown", observed_at or None, context or None)
        return {"kind": "tell", "decisions": [d.to_dict() for d in decisions]}

    def talk(self, text: str, source, observed_at, context, as_of) -> Dict[str, Any]:
        if is_question(text):
            return {"kind": "ask", "result": self.ask(text, context, as_of)}
        return {"kind": "tell", "decisions": self.ingest(text, source, observed_at, context)}

    def chaos(self, n: int, seed: Optional[int]) -> List[Dict[str, Any]]:
        with self._synced():
            items = generate(self.mesh, n, seed)
            self.save_soon()
            return items

    def review(self, memory_id: str, keep: bool) -> None:
        with self._synced():
            self.mesh.resolve_review(memory_id, keep)
            self.save_soon()

    def advance(self, days: float) -> str:
        with self._synced():
            self.mesh.advance(days)
            self.save_soon()
            return self.mesh.now().isoformat()

    def register_source(self, name: str, trust: float, kind: str) -> None:
        with self._synced():
            self.mesh.sources.register(name, trust, kind)
            self.save_soon()

    # ----------------------------------------------------------------- guided demo
    def _demo_step(self) -> Dict[str, Any]:
        if self.demo_idx >= len(DEMO):
            return {"done": True, "decisions": []}
        step = DEMO[self.demo_idx]
        self.demo_idx += 1
        if step.get("advance"):
            self.mesh.advance(step["advance"])
            return {"title": step["title"], "note": step["note"], "decisions": []}
        decisions = self.mesh.ingest(step["text"], step["source"], step["at"])
        return {"title": step["title"], "note": step["note"], "decisions": [d.to_dict() for d in decisions]}

    def demo_next(self) -> Dict[str, Any]:
        with self._synced():
            out = self._demo_step()
            self.save_soon()
            return out

    def demo_all(self) -> Dict[str, Any]:
        with self._synced():
            steps = []
            while self.demo_idx < len(DEMO):
                steps.append(self._demo_step())
            self.save_soon()
            return {"steps": steps}

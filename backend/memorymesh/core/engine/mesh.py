"""The MemoryMesh facade: composes the mixins and owns all state."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

from memorymesh.core.engine.confidence import ConfidenceMixin
from memorymesh.core.engine.persistence import PersistenceMixin
from memorymesh.core.engine.pipeline import PipelineMixin
from memorymesh.core.engine.review import ReviewMixin
from memorymesh.core.engine.revision import RevisionMixin
from memorymesh.core.engine.scoring import ScoringMixin
from memorymesh.core.engine.store import StoreMixin
from memorymesh.core.engine.views import ViewsMixin
from memorymesh.core.models import Decision, Memory
from memorymesh.core.params import Params
from memorymesh.core.trust import SourceRegistry
from memorymesh.nlp.extractor import RuleExtractor


class MemoryMesh(
    StoreMixin, ConfidenceMixin, ScoringMixin, ReviewMixin, PipelineMixin, RevisionMixin, ViewsMixin, PersistenceMixin
):
    """Bitemporal belief revision over a provenance-tracked memory graph.

    For every incoming claim it decides REINFORCE / REPLACE / MODIFY / COEXIST / REJECT / DISPUTE / RETRACT /
    BACKFILL / NEW and records *why* with numeric scores.
    """

    def __init__(
        self,
        extractor=None,
        sources: Optional[SourceRegistry] = None,
        clock: str = "data",
        params: Optional[Params] = None,
    ):
        """clock='data': 'now' = latest timestamp seen (deterministic demos/tests).
        clock='real': 'now' = wall clock."""
        self.extractor = extractor or RuleExtractor()
        self.sources = sources or SourceRegistry()
        self.clock = clock
        self.p = params or Params()
        self._by_slot: Dict[Tuple[str, str], List[str]] = {}  # (subject, attribute) -> memory ids
        self._by_subject: Dict[str, List[str]] = {}
        self._dependents: Dict[str, List[str]] = {}  # premise id -> dependent ids
        self._counts: Dict[str, int] = {}
        self._vol_changes: Dict[str, float] = {}  # attribute -> accepted changes observed
        self._vol_exposure: Dict[str, float] = {}  # attribute -> slot-days observed
        self._seen: Dict[Tuple[str, str], List[datetime]] = {}  # slot -> [first, last] evidence time
        self._values: Dict[str, Set[str]] = {}  # attribute -> distinct values seen (alternatives)
        self.memories: Dict[str, Memory] = {}
        self.edges: List[Dict[str, str]] = []
        self.decisions: List[Decision] = []
        self.entities: Dict[str, str] = {}
        self.aliases: Dict[str, str] = {}
        self.entity_merges: List[Dict] = []  # automatic fuzzy merges, kept for audit / undo
        self._id_buckets: Dict[tuple, List[str]] = {}  # identifier-token signature -> entity keys (fuzzy prefilter)
        self.trace: List[Dict] = []  # one light state patch per operation, for step-by-step replay
        self._tracing = True
        self._sim_now: Optional[datetime] = None
        self._n_mem = 0
        self._n_dec = 0

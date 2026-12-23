"""KST-inspired binary-search prerequisite diagnostic and frontier lock helper.

Over a ``KnowledgePoint.prerequisite_ids`` DAG:
  * Passing node ``X`` marks ``X`` mastered and infers all transitive
    ancestors as ``inferred_mastered`` (skipping redundant lower probes).
  * Failing node ``X`` marks ``X`` as a ``gap`` and infers all transitive
    descendants as ``inferred_gap`` (narrowing downward).
  * ``next_probe_node()`` picks the unknown node that best splits the remaining
    unknown DAG (maximizing ``min(1 + unknown_ancestors, 1 + unknown_descendants)``),
    bracketing exact learner floor & ceiling in O(log N) probes.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Literal

from deeptutor.learning.models import KnowledgePoint, LearningProgress

DiagnosticNodeState = Literal[
    "unknown",
    "mastered",
    "inferred_mastered",
    "gap",
    "inferred_gap",
]


def _build_dag_maps(
    progress: LearningProgress,
) -> tuple[list[str], dict[str, list[str]], dict[str, list[str]]]:
    order: list[str] = []
    seen: set[str] = set()
    for module in sorted(progress.modules, key=lambda m: m.order):
        for kp in module.knowledge_points:
            if kp.id not in seen:
                seen.add(kp.id)
                order.append(kp.id)
    prereqs: dict[str, list[str]] = {nid: [] for nid in order}
    dependents: dict[str, list[str]] = {nid: [] for nid in order}
    for module in sorted(progress.modules, key=lambda m: m.order):
        for kp in module.knowledge_points:
            for pid in kp.prerequisite_ids:
                if pid in seen and pid != kp.id:
                    if pid not in prereqs[kp.id]:
                        prereqs[kp.id].append(pid)
                    if kp.id not in dependents[pid]:
                        dependents[pid].append(kp.id)
    return order, prereqs, dependents


def _transitive_closure(start: str, adjacency: dict[str, list[str]]) -> set[str]:
    visited: set[str] = set()
    queue: deque[str] = deque(adjacency.get(start, ()))
    while queue:
        cur = queue.popleft()
        if cur in visited or cur == start:
            continue
        visited.add(cur)
        for nxt in adjacency.get(cur, ()):
            if nxt not in visited:
                queue.append(nxt)
    return visited


def is_frontier_locked(progress: LearningProgress, kp: KnowledgePoint) -> bool:
    """Return True when any in-graph prerequisite of ``kp`` is not yet mastered."""
    if not kp.prerequisite_ids:
        return False
    from deeptutor.learning.policy import find_knowledge_point, is_mastered

    for pid in kp.prerequisite_ids:
        if pid in progress.learner_mastery_overrides:
            continue
        prereq_kp, _mid, _mname = find_knowledge_point(progress, pid)
        if prereq_kp is None:
            continue
        if not is_mastered(progress, prereq_kp):
            return True
    return False


def frontier_unlocked_nodes(progress: LearningProgress) -> list[str]:
    """Return unmastered node IDs whose prerequisites are all satisfied."""
    from deeptutor.learning.policy import is_mastered

    unlocked: list[str] = []
    for module in sorted(progress.modules, key=lambda m: m.order):
        for kp in module.knowledge_points:
            if is_mastered(progress, kp):
                continue
            if not is_frontier_locked(progress, kp):
                unlocked.append(kp.id)
    return unlocked


@dataclass
class KstDiagnosticSession:
    """In-memory KST-inspired binary-search diagnostic session over a prerequisite DAG."""

    node_order: list[str]
    prereqs: dict[str, list[str]]
    dependents: dict[str, list[str]]
    states: dict[str, DiagnosticNodeState] = field(default_factory=dict)
    probes_asked: int = 0

    def __post_init__(self) -> None:
        for nid in self.node_order:
            self.states.setdefault(nid, "unknown")

    @classmethod
    def from_progress(cls, progress: LearningProgress) -> KstDiagnosticSession:
        order, prereqs, dependents = _build_dag_maps(progress)
        session = cls(node_order=order, prereqs=prereqs, dependents=dependents)
        for nid in order:
            if (
                progress.qualitative_mastery.get(nid) is True
                or float(progress.mastery_levels.get(nid, 0.0)) >= 0.85
            ):
                session.states[nid] = "mastered"
            elif str(progress.stage_failure_notes.get(nid) or "").startswith("gap:"):
                session.states[nid] = "gap"
        return session

    def ancestors(self, node_id: str) -> set[str]:
        return _transitive_closure(node_id, self.prereqs)

    def descendants(self, node_id: str) -> set[str]:
        return _transitive_closure(node_id, self.dependents)

    def record_outcome(self, node_id: str, passed: bool) -> dict[str, Any]:
        """Update DAG belief state from one probe result and prune redundant branches."""
        if node_id not in self.states:
            return {
                "node_id": node_id,
                "passed": passed,
                "inferred_mastered": [],
                "inferred_gaps": [],
            }
        self.probes_asked += 1
        inferred_mastered: list[str] = []
        inferred_gaps: list[str] = []

        if passed:
            self.states[node_id] = "mastered"
            for anc in sorted(self.ancestors(node_id)):
                if self.states.get(anc) == "unknown":
                    self.states[anc] = "inferred_mastered"
                    inferred_mastered.append(anc)
        else:
            self.states[node_id] = "gap"
            for desc in sorted(self.descendants(node_id)):
                if self.states.get(desc) == "unknown":
                    self.states[desc] = "inferred_gap"
                    inferred_gaps.append(desc)

        return {
            "node_id": node_id,
            "passed": passed,
            "inferred_mastered": inferred_mastered,
            "inferred_gaps": inferred_gaps,
            "probes_asked": self.probes_asked,
        }

    def next_probe_node(self) -> str | None:
        """Select the unknown node maximizing information-gain DAG split."""
        unknown = [nid for nid in self.node_order if self.states.get(nid) == "unknown"]
        if not unknown:
            return None
        best_id = unknown[0]
        best_score = -1
        for nid in unknown:
            u_anc = sum(1 for a in self.ancestors(nid) if self.states.get(a) == "unknown")
            u_desc = sum(1 for d in self.descendants(nid) if self.states.get(d) == "unknown")
            # Best binary split minimizes worst-case remaining unknown branch
            score = min(1 + u_anc, 1 + u_desc)
            if score > best_score:
                best_score = score
                best_id = nid
        return best_id

    def floor_and_ceiling(self) -> dict[str, list[str]]:
        """Summarize highest mastered floor nodes and lowest gap ceiling nodes."""
        mastered = {
            nid for nid, st in self.states.items() if st in {"mastered", "inferred_mastered"}
        }
        gaps = {nid for nid, st in self.states.items() if st in {"gap", "inferred_gap"}}

        floor = [
            nid
            for nid in self.node_order
            if nid in mastered and not any(d in mastered for d in self.dependents.get(nid, ()))
        ]
        ceiling = [
            nid
            for nid in self.node_order
            if nid in gaps and not any(p in gaps for p in self.prereqs.get(nid, ()))
        ]
        return {
            "mastered_floor": floor,
            "gap_ceiling": ceiling,
            "unknown": [nid for nid in self.node_order if self.states.get(nid) == "unknown"],
        }

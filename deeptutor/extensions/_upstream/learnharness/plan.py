"""Pure Python port of LearnHarness ``src/core/contracts/plan.ts`` + DAG validator.

Design invariants preserved verbatim from LearnHarness:
- A ``PlanTree`` carries structure ONLY (nodes, prerequisite edges, version).
- Node status (``current`` / ``visited`` / ``upcoming``) is DERIVED from quiz
  calls, never stored on the tree.
- Consecutive quiz calls on the same node collapse into one stay.
- Revisiting an earlier node (``a -> b -> a``) places ``a`` in BOTH ``visited``
  and ``current``, and ``current`` wins in ``derived_node_status``.
- Unknown or untagged ``node_id`` values are ignored.
"""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
import re
from typing import Any, Literal

PlanNodeStatus = Literal["current", "visited", "upcoming"]

_MERMAID_EDGE_RE = re.compile(
    r"^\s*([A-Za-z0-9_-]+)(?:\[\s*\"?([^\]\"]+)\"?\s*\])?\s*-->\s*"
    r"([A-Za-z0-9_-]+)(?:\[\s*\"?([^\]\"]+)\"?\s*\])?\s*$"
)
_MERMAID_NODE_RE = re.compile(r"^\s*([A-Za-z0-9_-]+)\[\s*\"?([^\]\"]+)\"?\s*\]\s*$")


@dataclass(frozen=True, slots=True)
class PlanNode:
    """Single concept node in a session-scoped prerequisite DAG."""

    id: str
    title: str
    summary: str = ""


@dataclass(frozen=True, slots=True)
class PlanEdge:
    """Directed prerequisite edge: ``from_id`` must precede ``to_id``."""

    from_id: str
    to_id: str


@dataclass(frozen=True, slots=True)
class PlanTree:
    """Session-scoped prerequisite DAG authored by the teacher."""

    nodes: tuple[PlanNode, ...] = field(default_factory=tuple)
    edges: tuple[PlanEdge, ...] = field(default_factory=tuple)
    version: int = 1


@dataclass(frozen=True, slots=True)
class DerivedPlanStatuses:
    """Derived position view over a ``PlanTree`` (never persisted)."""

    current: str | None
    visited: frozenset[str]


def validate_plan_tree(tree: PlanTree) -> None:
    """Validate node uniqueness, edge endpoints, and DAG acyclicity.

    Raises ``ValueError`` with a descriptive message (including the cycle path
    when a cycle is detected).
    """
    seen_ids: set[str] = set()
    for node in tree.nodes:
        if not node.id or not node.id.strip():
            raise ValueError("PlanNode.id must be a non-empty string")
        if node.id in seen_ids:
            raise ValueError(f"Duplicate PlanNode id: {node.id!r}")
        seen_ids.add(node.id)

    adj: dict[str, list[str]] = {node.id: [] for node in tree.nodes}
    for edge in tree.edges:
        if edge.from_id not in seen_ids:
            raise ValueError(f"Dangling PlanEdge source: {edge.from_id!r}")
        if edge.to_id not in seen_ids:
            raise ValueError(f"Dangling PlanEdge target: {edge.to_id!r}")
        if edge.from_id == edge.to_id:
            raise ValueError(f"Self-loop detected on node: {edge.from_id!r}")
        adj[edge.from_id].append(edge.to_id)

    # 3-color DFS: 0 = unvisited, 1 = visiting (on stack), 2 = done
    color: dict[str, int] = {nid: 0 for nid in adj}
    stack: list[str] = []

    def dfs(node_id: str) -> None:
        color[node_id] = 1
        stack.append(node_id)
        for nxt in adj[node_id]:
            if color[nxt] == 1:
                cycle_start = stack.index(nxt)
                cycle_path = " -> ".join([*stack[cycle_start:], nxt])
                raise ValueError(f"Cycle detected in PlanTree: {cycle_path}")
            if color[nxt] == 0:
                dfs(nxt)
        stack.pop()
        color[node_id] = 2

    for node in tree.nodes:
        if color[node.id] == 0:
            dfs(node.id)


def topological_order(tree: PlanTree) -> list[str]:
    """Return node IDs in deterministic topological order (Kahn's algorithm)."""
    validate_plan_tree(tree)
    in_degree: dict[str, int] = {node.id: 0 for node in tree.nodes}
    adj: dict[str, list[str]] = defaultdict(list)
    for edge in tree.edges:
        adj[edge.from_id].append(edge.to_id)
        in_degree[edge.to_id] += 1

    queue: deque[str] = deque(node.id for node in tree.nodes if in_degree[node.id] == 0)
    order: list[str] = []
    while queue:
        nid = queue.popleft()
        order.append(nid)
        for nxt in adj[nid]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                queue.append(nxt)
    return order


def parse_mermaid_plan(mermaid_text: str, *, version: int = 1) -> PlanTree:
    """Parse a Mermaid ``graph TD`` / ``flowchart TD`` block into a validated ``PlanTree``."""
    nodes_by_id: dict[str, PlanNode] = {}
    edges: list[PlanEdge] = []
    seen_edges: set[tuple[str, str]] = set()

    def ensure_node(nid: str, title: str | None = None) -> None:
        clean_title = (title or "").strip()
        if nid not in nodes_by_id:
            nodes_by_id[nid] = PlanNode(id=nid, title=clean_title or nid)
        elif clean_title and nodes_by_id[nid].title == nid:
            nodes_by_id[nid] = PlanNode(id=nid, title=clean_title)

    for raw_line in mermaid_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("%%") or line.startswith("```"):
            continue
        lower = line.lower()
        if lower.startswith(("graph ", "flowchart ", "subgraph ", "end", "classdef ", "class ")):
            continue
        edge_match = _MERMAID_EDGE_RE.match(line)
        if edge_match:
            src_id, src_label, dst_id, dst_label = edge_match.groups()
            ensure_node(src_id, src_label)
            ensure_node(dst_id, dst_label)
            pair = (src_id, dst_id)
            if pair not in seen_edges:
                seen_edges.add(pair)
                edges.append(PlanEdge(from_id=src_id, to_id=dst_id))
            continue
        node_match = _MERMAID_NODE_RE.match(line)
        if node_match:
            nid, label = node_match.groups()
            ensure_node(nid, label)

    tree = PlanTree(nodes=tuple(nodes_by_id.values()), edges=tuple(edges), version=version)
    validate_plan_tree(tree)
    return tree


def derived_node_status(statuses: DerivedPlanStatuses, node_id: str) -> PlanNodeStatus:
    """Return the render status for ``node_id`` (``current`` beats ``visited``)."""
    if statuses.current == node_id:
        return "current"
    if node_id in statuses.visited:
        return "visited"
    return "upcoming"


def derive_plan_statuses(
    tree: PlanTree,
    quiz_events: Iterable[Mapping[str, Any] | str],
) -> DerivedPlanStatuses:
    """Derive ``current`` and ``visited`` node IDs from tagged quiz/explain calls.

    Accepts either raw node ID strings or mapping objects with ``nodeId`` / ``node_id``
    (matching LearnHarness's ``derivePlanStatuses``).
    """
    valid_ids = {node.id for node in tree.nodes}
    runs: list[str] = []
    for event in quiz_events:
        if isinstance(event, str):
            node_id: Any = event
        else:
            node_id = event.get("nodeId") or event.get("node_id")
        if not isinstance(node_id, str) or node_id not in valid_ids:
            continue
        if not runs or runs[-1] != node_id:
            runs.append(node_id)

    current = runs[-1] if runs else None
    visited = frozenset(runs[:-1])
    return DerivedPlanStatuses(current=current, visited=visited)

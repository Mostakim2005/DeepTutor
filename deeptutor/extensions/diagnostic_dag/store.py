"""Per-workspace JSON persistence for LearnHarness Diagnostic DAG state."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any, Literal

from deeptutor.extensions._upstream.learnharness import (
    CoverageEntry,
    PlanEdge,
    PlanNode,
    PlanTree,
    derive_plan_statuses,
    derived_node_status,
    parse_mermaid_plan,
    topological_order,
    validate_plan_tree,
)
from deeptutor.services.file_io import atomic_write_json
from deeptutor.services.path_service import get_path_service

DiagnosticStage = Literal["measure", "plan", "teach", "practice"]
NodeMasteryLabel = Literal["unmeasured", "gap", "in_progress", "verified"]

_VALID_STAGES: frozenset[str] = frozenset({"measure", "plan", "teach", "practice"})
_VALID_NODE_STATES: frozenset[str] = frozenset({"unmeasured", "gap", "in_progress", "verified"})


def _safe_workspace_id(workspace_id: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (workspace_id or "").strip()).strip("._-")
    return cleaned or "default"


def diagnostic_dag_path(
    workspace_id: str,
    *,
    base_dir: Path | str | None = None,
) -> Path:
    """Resolve ``data/user/workspaces/<workspace_id>/diagnostic_dag.json``."""
    safe_ws = _safe_workspace_id(workspace_id)
    root = (
        Path(base_dir)
        if base_dir is not None
        else get_path_service().user_data_dir / "workspaces"
    )
    return root / safe_ws / "diagnostic_dag.json"


@dataclass
class DiagnosticDagState:
    workspace_id: str
    stage: DiagnosticStage = "measure"
    plan: PlanTree = field(default_factory=PlanTree)
    quiz_events: list[dict[str, Any]] = field(default_factory=list)
    coverage_entries: list[CoverageEntry] = field(default_factory=list)
    node_states: dict[str, NodeMasteryLabel] = field(default_factory=dict)
    fsrs_states: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": 1,
            "workspace_id": self.workspace_id,
            "stage": self.stage,
            "plan": {
                "version": self.plan.version,
                "nodes": [
                    {"id": n.id, "title": n.title, "summary": n.summary}
                    for n in self.plan.nodes
                ],
                "edges": [
                    {"from": e.from_id, "to": e.to_id}
                    for e in self.plan.edges
                ],
            },
            "quiz_events": list(self.quiz_events),
            "coverage_entries": [
                {"chat_id": entry.chat_id, "fp": entry.fp}
                for entry in self.coverage_entries
            ],
            "node_states": dict(self.node_states),
            "fsrs_states": dict(self.fsrs_states),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, workspace_id: str) -> DiagnosticDagState:
        raw_stage = str(data.get("stage") or "measure").strip().lower()
        stage: DiagnosticStage = raw_stage if raw_stage in _VALID_STAGES else "measure"  # type: ignore[assignment]

        raw_plan = data.get("plan") if isinstance(data.get("plan"), dict) else {}
        nodes = tuple(
            PlanNode(
                id=str(n.get("id") or "").strip(),
                title=str(n.get("title") or n.get("id") or "").strip(),
                summary=str(n.get("summary") or ""),
            )
            for n in (raw_plan.get("nodes") or [])
            if isinstance(n, dict) and str(n.get("id") or "").strip()
        )
        edges = tuple(
            PlanEdge(
                from_id=str(e.get("from") or e.get("from_id") or "").strip(),
                to_id=str(e.get("to") or e.get("to_id") or "").strip(),
            )
            for e in (raw_plan.get("edges") or [])
            if isinstance(e, dict)
            and str(e.get("from") or e.get("from_id") or "").strip()
            and str(e.get("to") or e.get("to_id") or "").strip()
        )
        version = int(raw_plan.get("version") or 1)
        tree = PlanTree(nodes=nodes, edges=edges, version=version)
        if nodes:
            validate_plan_tree(tree)

        quiz_events = [
            dict(ev)
            for ev in (data.get("quiz_events") or [])
            if isinstance(ev, dict)
        ]
        coverage_entries = [
            CoverageEntry(
                chat_id=str(c.get("chat_id") or ""),
                fp=str(c.get("fp") or ""),
            )
            for c in (data.get("coverage_entries") or [])
            if isinstance(c, dict) and c.get("chat_id") and c.get("fp")
        ]
        node_states: dict[str, NodeMasteryLabel] = {}
        raw_states = data.get("node_states")
        if isinstance(raw_states, dict):
            for nid, st in raw_states.items():
                clean_st = str(st or "").strip().lower()
                node_states[str(nid)] = (
                    clean_st if clean_st in _VALID_NODE_STATES else "unmeasured"  # type: ignore[assignment]
                )
        for node in nodes:
            node_states.setdefault(node.id, "unmeasured")

        fsrs_states = (
            dict(data.get("fsrs_states"))
            if isinstance(data.get("fsrs_states"), dict)
            else {}
        )
        return cls(
            workspace_id=str(data.get("workspace_id") or workspace_id),
            stage=stage,
            plan=tree,
            quiz_events=quiz_events,
            coverage_entries=coverage_entries,
            node_states=node_states,
            fsrs_states=fsrs_states,
        )

    def to_mermaid(self) -> str:
        lines = ["graph TD"]
        for node in self.plan.nodes:
            safe_title = node.title.replace('"', "'")
            lines.append(f'    {node.id}["{safe_title}"]')
        for edge in self.plan.edges:
            lines.append(f"    {edge.from_id} --> {edge.to_id}")
        return "\n".join(lines) + "\n"

    def derived_view(self) -> dict[str, Any]:
        statuses = derive_plan_statuses(self.plan, self.quiz_events)
        order = topological_order(self.plan) if self.plan.nodes else []
        nodes_view = [
            {
                "id": node.id,
                "title": node.title,
                "summary": node.summary,
                "status": derived_node_status(statuses, node.id),
                "mastery": self.node_states.get(node.id, "unmeasured"),
                "fsrs": self.fsrs_states.get(node.id),
            }
            for node in self.plan.nodes
        ]
        return {
            "workspace_id": self.workspace_id,
            "stage": self.stage,
            "version": self.plan.version,
            "current_node_id": statuses.current,
            "visited_node_ids": sorted(statuses.visited),
            "topological_order": order,
            "nodes": nodes_view,
            "edges": [{"from": e.from_id, "to": e.to_id} for e in self.plan.edges],
            "mermaid": self.to_mermaid(),
        }


class DiagnosticDagStore:
    """File-backed store for per-workspace Diagnostic DAG state."""

    def __init__(self, base_dir: Path | str | None = None) -> None:
        self.base_dir = Path(base_dir) if base_dir is not None else None

    def path_for(self, workspace_id: str) -> Path:
        return diagnostic_dag_path(workspace_id, base_dir=self.base_dir)

    def load(self, workspace_id: str) -> DiagnosticDagState:
        path = self.path_for(workspace_id)
        if not path.is_file():
            return DiagnosticDagState(workspace_id=workspace_id)
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return DiagnosticDagState(workspace_id=workspace_id)
        return DiagnosticDagState.from_dict(raw, workspace_id=workspace_id)

    def save(self, state: DiagnosticDagState) -> Path:
        if state.plan.nodes:
            validate_plan_tree(state.plan)
        path = self.path_for(state.workspace_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(path, state.to_dict())
        return path

    def set_plan_from_mermaid(
        self,
        workspace_id: str,
        mermaid_text: str,
        *,
        version: int | None = None,
    ) -> DiagnosticDagState:
        state = self.load(workspace_id)
        next_version = version if version is not None else (state.plan.version + 1 if state.plan.nodes else 1)
        tree = parse_mermaid_plan(mermaid_text, version=next_version)
        validate_plan_tree(tree)
        state.plan = tree
        for node in tree.nodes:
            state.node_states.setdefault(node.id, "unmeasured")
        self.save(state)
        return state

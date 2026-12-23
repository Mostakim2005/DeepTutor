"""Single-truth DAG projection between canonical ``LearningProgress`` and ``PlanDagCanvas`` JSON.

Replaces duplicate mastery tracking in ``diagnostic_dag.json`` by deriving
node statuses, mastery labels, prerequisite edges, and Mermaid ``graph TD``
directly from ``LearningProgress.modules[*].knowledge_points[*]`` and their
``prerequisite_ids``. Legacy ``diagnostic_dag.json`` files remain readable as a
one-time migration fallback when no ``LearningProgress`` modules exist yet.
"""

from __future__ import annotations

from typing import Any

from deeptutor.extensions._upstream.learnharness import (
    PlanEdge,
    PlanNode,
    PlanTree,
    derive_plan_statuses,
    derived_node_status,
    parse_mermaid_plan,
    topological_order,
    validate_plan_tree,
)
from deeptutor.learning.models import (
    KnowledgePoint,
    KnowledgeType,
    LearningModule,
    LearningProgress,
    LearningStage,
)

_STAGE_TO_DAG_STAGE: dict[LearningStage, str] = {
    LearningStage.DIAGNOSTIC: "measure",
    LearningStage.EXPLAIN: "teach",
    LearningStage.FEYNMAN_CHECK: "teach",
    LearningStage.PRACTICE: "practice",
    LearningStage.ERROR_DIAGNOSIS: "practice",
    LearningStage.REVIEW: "practice",
    LearningStage.COMPLETED: "practice",
}

_DAG_STAGE_TO_MODE: dict[str, str] = {
    "measure": "probe",
    "plan": "outline",
    "teach": "study",
    "practice": "review",
}


def _mastery_label(progress: LearningProgress, kp: KnowledgePoint) -> str:
    if kp.id in progress.qualitative_mastery:
        return "verified" if progress.qualitative_mastery[kp.id] else "gap"
    if kp.id in progress.mastery_levels:
        score = float(progress.mastery_levels[kp.id])
        if score >= 0.85:
            return "verified"
        if score >= 0.45:
            return "in_progress"
        return "gap"
    if any(
        err.knowledge_point_id == kp.id and err.status in {"active", "retrying"}
        for err in progress.error_records
    ):
        return "gap"
    if str(progress.stage_failure_notes.get(kp.id) or "").startswith("gap:"):
        return "gap"
    if kp.id in progress.explained_objectives or any(
        ev.knowledge_point_id == kp.id for ev in progress.learning_evidence
    ):
        return "in_progress"
    return "unmeasured"


def _progress_to_plan_tree(progress: LearningProgress) -> PlanTree:
    nodes: list[PlanNode] = []
    edges: list[PlanEdge] = []
    seen_ids: set[str] = set()
    for module in sorted(progress.modules, key=lambda m: m.order):
        for kp in module.knowledge_points:
            if kp.id in seen_ids:
                continue
            seen_ids.add(kp.id)
            nodes.append(
                PlanNode(
                    id=kp.id,
                    title=kp.name,
                    summary=module.objective or module.name,
                )
            )
    for module in sorted(progress.modules, key=lambda m: m.order):
        for kp in module.knowledge_points:
            for prereq_id in kp.prerequisite_ids:
                if prereq_id in seen_ids and prereq_id != kp.id:
                    edges.append(PlanEdge(from_id=prereq_id, to_id=kp.id))
    tree = PlanTree(nodes=tuple(nodes), edges=tuple(edges), version=max(1, progress.version or 1))
    if nodes:
        validate_plan_tree(tree)
    return tree


def _render_mermaid(tree: PlanTree) -> str:
    lines = ["graph TD"]
    for node in tree.nodes:
        safe_title = node.title.replace('"', "'")
        lines.append(f'    {node.id}["{safe_title}"]')
    for edge in tree.edges:
        lines.append(f"    {edge.from_id} --> {edge.to_id}")
    return "\n".join(lines) + "\n"


def _derive_quiz_events(progress: LearningProgress) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for kp_id, passed in progress.qualitative_mastery.items():
        events.append({"nodeId": kp_id, "type": "assess" if passed else "gap"})
    for ev in progress.learning_evidence:
        if ev.knowledge_point_id:
            events.append({"nodeId": ev.knowledge_point_id, "type": ev.assessment_type})
    for kp_id in progress.mastery_levels:
        if not any(e["nodeId"] == kp_id for e in events):
            events.append({"nodeId": kp_id, "type": "check"})
    return events


def progress_to_dag_view(
    progress: LearningProgress,
    *,
    stage: str | None = None,
    workspace_id: str | None = None,
) -> dict[str, Any]:
    """Project canonical ``LearningProgress`` into the ``PlanDagCanvas`` JSON contract."""
    tree = _progress_to_plan_tree(progress)
    quiz_events = _derive_quiz_events(progress)
    statuses = derive_plan_statuses(tree, quiz_events) if tree.nodes else None
    order = topological_order(tree) if tree.nodes else []

    active_stage = stage or _STAGE_TO_DAG_STAGE.get(progress.current_stage, "measure")
    if active_stage not in {"measure", "plan", "teach", "practice"}:
        active_stage = "measure"

    nodes_view: list[dict[str, Any]] = []
    for node in tree.nodes:
        kp_obj = next(
            (kp for m in progress.modules for kp in m.knowledge_points if kp.id == node.id),
            None,
        )
        rep = progress.repetition_states.get(node.id)
        fsrs_info = (
            {
                "stability": rep.stability,
                "difficulty": rep.difficulty,
                "retrievability": rep.retrievability,
                "next_review_at": rep.next_review_at,
                "lapses": rep.lapse_count,
            }
            if rep is not None
            else None
        )
        derived_status = derived_node_status(statuses, node.id) if statuses else "upcoming"
        if kp_obj is not None:
            mastery_label = _mastery_label(progress, kp_obj)
            if mastery_label == "verified":
                derived_status = "visited"
        else:
            mastery_label = "unmeasured"

        nodes_view.append(
            {
                "id": node.id,
                "title": node.title,
                "summary": node.summary,
                "status": derived_status,
                "mastery": mastery_label,
                "mastery_score": round(float(progress.mastery_levels.get(node.id, 0.0)), 3),
                "prerequisite_ids": list(kp_obj.prerequisite_ids) if kp_obj else [],
                "fsrs": fsrs_info,
            }
        )

    current_node_id = statuses.current if statuses else None
    if current_node_id is None and nodes_view:
        first_incomplete = next((n["id"] for n in nodes_view if n["mastery"] != "verified"), None)
        current_node_id = first_incomplete

    return {
        "workspace_id": workspace_id or progress.book_id,
        "path_id": progress.book_id,
        "source": "learning_progress",
        "stage": active_stage,
        "mode": _DAG_STAGE_TO_MODE.get(active_stage, "study"),
        "version": tree.version,
        "current_node_id": current_node_id,
        "visited_node_ids": sorted(statuses.visited) if statuses else [],
        "topological_order": order,
        "nodes": nodes_view,
        "edges": [{"from": e.from_id, "to": e.to_id} for e in tree.edges],
        "mermaid": _render_mermaid(tree),
    }


def apply_mermaid_plan_to_progress(
    progress: LearningProgress,
    mermaid_text: str,
    *,
    default_module_id: str = "dag-core",
    default_module_name: str = "Core Curriculum",
) -> tuple[LearningProgress, PlanTree]:
    """Parse Mermaid ``graph TD`` and sync into ``progress.modules`` + ``prerequisite_ids``.

    Preserves existing ``KnowledgePoint.type``, ``topic_source_ids``, mastery
    scores, qualitative verdicts, evidence, and FSRS states for surviving IDs.
    """
    tree = parse_mermaid_plan(mermaid_text, version=max(1, (progress.version or 0) + 1))
    validate_plan_tree(tree)

    prereqs: dict[str, list[str]] = {node.id: [] for node in tree.nodes}
    for edge in tree.edges:
        if edge.from_id not in prereqs[edge.to_id]:
            prereqs[edge.to_id].append(edge.from_id)

    existing_kps: dict[str, tuple[KnowledgePoint, str]] = {}
    module_names: dict[str, LearningModule] = {}
    for module in progress.modules:
        module_names[module.id] = module
        for kp in module.knowledge_points:
            existing_kps[kp.id] = (kp, module.id)

    order_ids = topological_order(tree)
    nodes_by_id = {node.id: node for node in tree.nodes}
    new_kps: list[KnowledgePoint] = []
    for node_id in order_ids:
        node = nodes_by_id[node_id]
        if node_id in existing_kps:
            old_kp, mod_id = existing_kps[node_id]
            new_kps.append(
                old_kp.model_copy(
                    update={
                        "name": node.title or old_kp.name,
                        "prerequisite_ids": prereqs[node_id],
                        "module_id": mod_id,
                    }
                )
            )
        else:
            new_kps.append(
                KnowledgePoint(
                    id=node.id,
                    name=node.title,
                    type=KnowledgeType.CONCEPT,
                    module_id=default_module_id,
                    prerequisite_ids=prereqs[node_id],
                )
            )

    grouped: dict[str, list[KnowledgePoint]] = {}
    for kp in new_kps:
        grouped.setdefault(kp.module_id, []).append(kp)

    modules_out: list[LearningModule] = []
    next_order = 0
    for mod in sorted(progress.modules, key=lambda m: m.order):
        if mod.id in grouped:
            modules_out.append(
                mod.model_copy(
                    update={"knowledge_points": grouped.pop(mod.id), "order": next_order}
                )
            )
            next_order += 1
    for mod_id, kps in grouped.items():
        name = module_names[mod_id].name if mod_id in module_names else default_module_name
        modules_out.append(
            LearningModule(
                id=mod_id,
                name=name,
                order=next_order,
                knowledge_points=kps,
            )
        )
        next_order += 1

    progress.modules = modules_out
    if modules_out and not progress.current_module_id:
        progress.current_module_id = modules_out[0].id
    for kp in new_kps:
        progress.knowledge_types.setdefault(kp.id, kp.type)
    return progress, tree


def load_unified_dag_view(
    workspace_id: str,
    *,
    learning_store: Any = None,
    legacy_store: Any = None,
    stage: str | None = None,
) -> dict[str, Any]:
    """Read canonical ``LearningProgress`` DAG projection, with legacy JSON fallback."""
    if learning_store is None:
        from deeptutor.learning.storage import LearningStore

        learning_store = LearningStore()

    progress = learning_store.load(workspace_id)
    if progress is not None and progress.modules:
        return progress_to_dag_view(progress, stage=stage, workspace_id=workspace_id)

    if legacy_store is not None:
        legacy_path = legacy_store.path_for(workspace_id)
        if legacy_path.is_file():
            legacy_state = legacy_store.load(workspace_id)
            view = legacy_state.derived_view()
            view["path_id"] = workspace_id
            view["source"] = "legacy_fallback"
            view["mode"] = _DAG_STAGE_TO_MODE.get(view.get("stage", "measure"), "probe")
            return view

    empty = progress or LearningProgress(book_id=workspace_id)
    return progress_to_dag_view(empty, stage=stage, workspace_id=workspace_id)

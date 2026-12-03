import type { PlanEdge, PlanNodeStatus } from "@/features/_upstream/learnharness";

export type DiagnosticStage = "measure" | "plan" | "teach" | "practice";
export type NodeMasteryLabel = "unmeasured" | "gap" | "in_progress" | "verified";

export interface DiagnosticDagNode {
  id: string;
  title: string;
  summary: string;
  status: PlanNodeStatus;
  mastery: NodeMasteryLabel;
  fsrs?: Record<string, unknown> | null;
}

export interface DiagnosticDagView {
  workspace_id: string;
  stage: DiagnosticStage;
  version: number;
  current_node_id: string | null;
  visited_node_ids: string[];
  topological_order: string[];
  nodes: DiagnosticDagNode[];
  edges: PlanEdge[];
  mermaid: string;
}

export const DIAGNOSTIC_STAGES: ReadonlyArray<{
  id: DiagnosticStage;
  label: string;
}> = [
  { id: "measure", label: "Measure" },
  { id: "plan", label: "Plan" },
  { id: "teach", label: "Teach" },
  { id: "practice", label: "Practice" },
];

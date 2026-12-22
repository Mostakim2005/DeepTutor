import type { PlanEdge, PlanNodeStatus } from "@/features/_upstream/learnharness";

export type DiagnosticStage = "measure" | "plan" | "teach" | "practice";
export type UnifiedHarnessMode = "probe" | "outline" | "study" | "review";
export type NodeMasteryLabel = "unmeasured" | "gap" | "in_progress" | "verified";

export interface DiagnosticDagNode {
  id: string;
  title: string;
  summary: string;
  status: PlanNodeStatus;
  mastery: NodeMasteryLabel;
  mastery_score?: number;
  prerequisite_ids?: string[];
  fsrs?: Record<string, unknown> | null;
}

export interface DiagnosticDagView {
  workspace_id: string;
  path_id?: string;
  source?: "learning_progress" | "legacy_fallback";
  stage: DiagnosticStage;
  mode?: UnifiedHarnessMode;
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
  mode: UnifiedHarnessMode;
}> = [
  { id: "measure", label: "Probe", mode: "probe" },
  { id: "plan", label: "Outline", mode: "outline" },
  { id: "teach", label: "Study", mode: "study" },
  { id: "practice", label: "Review", mode: "review" },
];

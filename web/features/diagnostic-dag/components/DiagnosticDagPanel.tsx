"use client";

import { useState } from "react";
import { Download, ExternalLink, GitBranch } from "lucide-react";

import {
  PlanDagCanvas,
  type PlanNodeStatus,
} from "@/features/_upstream/learnharness";
import Button from "@/shared/ui/Button";

import {
  DIAGNOSTIC_STAGES,
  type DiagnosticDagView,
} from "../model/types";
import { useDiagnosticDag } from "../store/useDiagnosticDag";

export interface DiagnosticDagPanelProps {
  workspaceId: string;
  initialDag?: DiagnosticDagView;
  onSelectNode?: (nodeId: string) => void;
}

const STATUS_BADGE_CLASS: Record<PlanNodeStatus, string> = {
  current:
    "bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-200",
  visited:
    "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200",
  upcoming:
    "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300",
};

export function DiagnosticDagPanel({
  workspaceId,
  initialDag,
  onSelectNode,
}: DiagnosticDagPanelProps) {
  const { dag: fetchedDag, error, setStage, exportObsidian } =
    useDiagnosticDag(workspaceId);
  const dag = fetchedDag ?? initialDag ?? null;
  const [obsidianUri, setObsidianUri] = useState<string | null>(null);

  const handleDownloadMermaid = () => {
    if (!dag?.mermaid) return;
    const blob = new Blob([dag.mermaid], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${workspaceId}-diagnostic-dag.mmd`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
          <GitBranch className="h-4 w-4 text-teal-600" />
          <span>Diagnostic DAG</span>
          {dag?.mode && (
            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-slate-700 dark:bg-slate-800 dark:text-slate-300">
              {dag.mode}
            </span>
          )}
          {dag?.source === "legacy_fallback" && (
            <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:bg-amber-900/40 dark:text-amber-200">
              legacy
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {dag?.mermaid && (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={handleDownloadMermaid}
            >
              <Download className="mr-1 h-3 w-3" />
              <span>.mmd</span>
            </Button>
          )}
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={async () => {
              const res = await exportObsidian();
              setObsidianUri(res.obsidian_uri);
            }}
          >
            <ExternalLink className="mr-1 h-3 w-3" />
            <span>Obsidian</span>
          </Button>
        </div>
      </div>

      <div
        className="flex flex-wrap gap-1.5"
        role="group"
        aria-label="Learning stage transitions"
      >
        {DIAGNOSTIC_STAGES.map((stageItem) => {
          const active = dag?.stage === stageItem.id || dag?.mode === stageItem.mode;
          return (
            <button
              key={stageItem.id}
              type="button"
              aria-pressed={active}
              onClick={() => void setStage(stageItem.id)}
              className={
                active
                  ? "rounded-full bg-teal-600 px-2.5 py-0.5 text-xs font-medium text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-1"
                  : "rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 hover:bg-slate-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-1 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
              }
            >
              {stageItem.label}
            </button>
          );
        })}
      </div>

      {error && (
        <p className="text-xs text-rose-600 dark:text-rose-400">{error}</p>
      )}
      {obsidianUri && (
        <p className="text-xs text-emerald-600 dark:text-emerald-400">
          {obsidianUri}
        </p>
      )}

      <PlanDagCanvas
        nodes={dag?.nodes ?? []}
        edges={dag?.edges ?? []}
        onNodeClick={onSelectNode}
      />

      {dag && dag.nodes.length > 0 && (
        <div className="flex flex-wrap gap-1.5 pt-1">
          {dag.nodes.map((node) => (
            <button
              key={node.id}
              type="button"
              onClick={() => onSelectNode?.(node.id)}
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium ${STATUS_BADGE_CLASS[node.status]}`}
            >
              <span>{node.title}</span>
              <span className="opacity-75">({node.status})</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

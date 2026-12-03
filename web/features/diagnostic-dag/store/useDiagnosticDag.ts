"use client";

import { useCallback, useEffect, useState } from "react";

import type { DiagnosticDagView, DiagnosticStage } from "../model/types";
import {
  exportDiagnosticDagToObsidian,
  fetchDiagnosticDag,
  transitionDiagnosticDagStage,
  updateDiagnosticDagPlan,
} from "../transport/api";

export function useDiagnosticDag(workspaceId: string) {
  const [dag, setDag] = useState<DiagnosticDagView | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!workspaceId) return;
    setLoading(true);
    setError(null);
    try {
      const next = await fetchDiagnosticDag(workspaceId);
      setDag(next);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [workspaceId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const saveMermaid = useCallback(
    async (mermaid: string, stage?: DiagnosticStage) => {
      const next = await updateDiagnosticDagPlan(workspaceId, mermaid, stage);
      setDag(next);
      return next;
    },
    [workspaceId],
  );

  const setStage = useCallback(
    async (stage: DiagnosticStage, mermaid?: string) => {
      const next = await transitionDiagnosticDagStage(workspaceId, stage, mermaid);
      setDag(next);
      return next;
    },
    [workspaceId],
  );

  const exportObsidian = useCallback(async () => {
    return exportDiagnosticDagToObsidian(workspaceId);
  }, [workspaceId]);

  return {
    dag,
    loading,
    error,
    refresh,
    saveMermaid,
    setStage,
    exportObsidian,
  };
}

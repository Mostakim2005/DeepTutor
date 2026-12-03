"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import {
  applyBulkSourceContext,
  computeSourceSelections,
  type ContextMode,
  type SourceContextDefault,
} from "@/features/_upstream/open-notebook";

import {
  buildNotebookSourceContextPayload,
  type InsightExportResult,
  type NotebookSourceContextPayload,
  type NotebookSourceEntry,
  type SourceInsightRecord,
  type TransformationRecord,
} from "../model/types";
import {
  executeTransformation,
  exportInsightToObsidian,
  fetchSourceInsights,
  fetchTransformations,
} from "../transport/api";

export function useNotebookSources(sources: ReadonlyArray<NotebookSourceEntry>) {
  const [transformations, setTransformations] = useState<TransformationRecord[]>([]);
  const [insightsBySource, setInsightsBySource] = useState<
    Record<string, SourceInsightRecord[]>
  >({});
  const [modes, setModes] = useState<Record<string, ContextMode>>({});
  const [busySourceId, setBusySourceId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchTransformations()
      .then((items) => {
        if (active) setTransformations(items);
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : String(err));
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const sourceLikes = sources.map((s) => ({
      id: s.id,
      insights_count:
        insightsBySource[s.id]?.length ?? s.insightsCount ?? 0,
      status: s.status ?? "completed",
    }));
    setModes((prev) => computeSourceSelections(prev, sourceLikes, "include"));
  }, [sources, insightsBySource]);

  const setSourceMode = useCallback((sourceId: string, mode: ContextMode) => {
    setModes((prev) => ({ ...prev, [sourceId]: mode }));
  }, []);

  const setAllModes = useCallback(
    (action: SourceContextDefault) => {
      const sourceLikes = sources.map((s) => ({
        id: s.id,
        insights_count:
          insightsBySource[s.id]?.length ?? s.insightsCount ?? 0,
        status: s.status ?? "completed",
      }));
      setModes((prev) => applyBulkSourceContext(prev, sourceLikes, action));
    },
    [sources, insightsBySource],
  );

  const loadInsights = useCallback(async (sourceId: string) => {
    const cards = await fetchSourceInsights(sourceId);
    setInsightsBySource((prev) => ({ ...prev, [sourceId]: cards }));
    return cards;
  }, []);

  const runTransformation = useCallback(
    async (source: NotebookSourceEntry, transformationName: string) => {
      setBusySourceId(source.id);
      setError(null);
      try {
        const card = await executeTransformation({
          sourceId: source.id,
          content: source.fullText,
          transformationName,
          title: source.title,
          url: source.url,
        });
        setInsightsBySource((prev) => ({
          ...prev,
          [source.id]: [card, ...(prev[source.id] ?? [])],
        }));
        return card;
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : String(err);
        setError(msg);
        throw err;
      } finally {
        setBusySourceId(null);
      }
    },
    [],
  );

  const exportInsight = useCallback(
    async (insightId: string): Promise<InsightExportResult> => {
      return exportInsightToObsidian(insightId);
    },
    [],
  );

  const turnContextEntries = useMemo<NotebookSourceContextPayload[]>(
    () => buildNotebookSourceContextPayload(sources, modes, insightsBySource),
    [sources, modes, insightsBySource],
  );

  return {
    transformations,
    insightsBySource,
    modes,
    busySourceId,
    error,
    setSourceMode,
    setAllModes,
    loadInsights,
    runTransformation,
    exportInsight,
    turnContextEntries,
  };
}

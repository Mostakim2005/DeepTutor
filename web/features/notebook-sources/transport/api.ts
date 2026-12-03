import { apiFetch } from "@/shared/api/client";

import type {
  InsightExportResult,
  SourceInsightRecord,
  TransformationRecord,
} from "../model/types";

const BASE = "/api/pentagram/transformations";

async function readJsonOrThrow<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const text = await response.text().catch(() => "");
    throw new Error(text || `Request failed with HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function fetchTransformations(): Promise<TransformationRecord[]> {
  const res = await apiFetch(BASE, { method: "GET" });
  return readJsonOrThrow<TransformationRecord[]>(res);
}

export async function executeTransformation(params: {
  sourceId: string;
  content: string;
  transformationId?: string;
  transformationName?: string;
  title?: string;
  url?: string;
}): Promise<SourceInsightRecord> {
  const res = await apiFetch(`${BASE}/execute`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      source_id: params.sourceId,
      content: params.content,
      transformation_id: params.transformationId ?? null,
      transformation_name: params.transformationName ?? null,
      title: params.title ?? "",
      url: params.url ?? "",
    }),
  });
  return readJsonOrThrow<SourceInsightRecord>(res);
}

export async function fetchSourceInsights(
  sourceId: string,
): Promise<SourceInsightRecord[]> {
  const res = await apiFetch(`${BASE}/insights/${encodeURIComponent(sourceId)}`, {
    method: "GET",
  });
  return readJsonOrThrow<SourceInsightRecord[]>(res);
}

export async function exportInsightToObsidian(
  insightId: string,
  vaultName = "Nihon",
): Promise<InsightExportResult> {
  const res = await apiFetch(
    `${BASE}/insights/${encodeURIComponent(insightId)}/export-obsidian`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ vault_name: vaultName }),
    },
  );
  return readJsonOrThrow<InsightExportResult>(res);
}

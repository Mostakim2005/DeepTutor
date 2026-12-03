import { apiFetch } from "@/shared/api/client";

import type { DiagnosticDagView, DiagnosticStage } from "../model/types";

const BASE = "/api/pentagram/diagnostic-dag";

async function readJsonOrThrow<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const text = await response.text().catch(() => "");
    throw new Error(text || `Request failed with HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function fetchDiagnosticDag(
  workspaceId: string,
): Promise<DiagnosticDagView> {
  const res = await apiFetch(`${BASE}/${encodeURIComponent(workspaceId)}`, {
    method: "GET",
  });
  return readJsonOrThrow<DiagnosticDagView>(res);
}

export async function updateDiagnosticDagPlan(
  workspaceId: string,
  mermaid: string,
  stage?: DiagnosticStage,
): Promise<DiagnosticDagView> {
  const res = await apiFetch(`${BASE}/${encodeURIComponent(workspaceId)}/plan`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mermaid, stage: stage ?? null }),
  });
  return readJsonOrThrow<DiagnosticDagView>(res);
}

export async function transitionDiagnosticDagStage(
  workspaceId: string,
  stage: DiagnosticStage,
  mermaid?: string,
): Promise<DiagnosticDagView> {
  const res = await apiFetch(
    `${BASE}/${encodeURIComponent(workspaceId)}/stage`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stage, mermaid: mermaid ?? null }),
    },
  );
  return readJsonOrThrow<DiagnosticDagView>(res);
}

export async function exportDiagnosticDagToObsidian(
  workspaceId: string,
): Promise<{ obsidian_uri: string; xref_id: string }> {
  const res = await apiFetch(
    `${BASE}/${encodeURIComponent(workspaceId)}/export-obsidian`,
    { method: "POST" },
  );
  return readJsonOrThrow<{ obsidian_uri: string; xref_id: string }>(res);
}

import type { ContextMode } from "@/features/_upstream/open-notebook";

export type BackendSourceContextMode = "off" | "summary" | "full";

export interface TransformationRecord {
  id: string;
  name: string;
  title: string;
  description: string;
  prompt: string;
  apply_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface SourceInsightRecord {
  id: string;
  source_id: string;
  transformation_id: string;
  title: string;
  content: string;
  url: string;
  created_at: string;
}

export interface InsightExportResult {
  xref_id: string;
  rel_path: string;
  note_path: string | null;
  obsidian_transport: string;
  obsidian_uri: string;
  rag_ingested: boolean;
  rag_status: number | null;
  rag_error: string | null;
}

export interface NotebookSourceEntry {
  id: string;
  title: string;
  url?: string;
  fullText: string;
  insightsCount?: number;
  status?: string | null;
}

export interface NotebookSourceContextPayload {
  source_id: string;
  title: string;
  mode: BackendSourceContextMode;
  summary_text: string;
  full_text: string;
  url: string;
}

export type ParadeeVoiceId =
  | "af_heart"
  | "am_puck"
  | "bf_isabella"
  | "bm_fable";

export interface PodcastSpeakerProfile {
  name: string;
  voice: ParadeeVoiceId;
  backstory: string;
  personality: string;
}

export const PARADEE_VOICE_OPTIONS: ReadonlyArray<{
  id: ParadeeVoiceId;
  label: string;
}> = [
  { id: "af_heart", label: "Heart (US Female)" },
  { id: "am_puck", label: "Puck (US Male)" },
  { id: "bf_isabella", label: "Isabella (UK Female)" },
  { id: "bm_fable", label: "Fable (UK Male)" },
];

export function toBackendContextMode(mode: ContextMode): BackendSourceContextMode {
  return mode === "insights" ? "summary" : mode;
}

export function buildNotebookSourceContextPayload(
  sources: ReadonlyArray<NotebookSourceEntry>,
  modes: Record<string, ContextMode>,
  insightsBySource: Record<string, ReadonlyArray<SourceInsightRecord>>,
): NotebookSourceContextPayload[] {
  return sources.map((source) => {
    const mode = modes[source.id] ?? "off";
    const insights = insightsBySource[source.id] ?? [];
    const summaryText = insights.map((card) => card.content.trim()).filter(Boolean).join("\n\n");
    return {
      source_id: source.id,
      title: source.title,
      mode: toBackendContextMode(mode),
      summary_text: summaryText,
      full_text: source.fullText,
      url: source.url ?? "",
    };
  });
}

export type ContextMode = "off" | "insights" | "full";
export type NoteContextMode = "off" | "full";
export type SourceContextDefault = "include" | "insights" | "full" | "exclude";
export type SourceBulkAction = Exclude<SourceContextDefault, "include">;

export interface SourceLike {
  id: string;
  insights_count: number;
  status?: string | null;
  command_id?: string | null;
}

export function includedMode(insightsCount: number): ContextMode {
  return insightsCount > 0 ? "insights" : "full";
}

export function bulkModeForSource(
  mode: SourceContextDefault,
  insightsCount: number,
): ContextMode {
  switch (mode) {
    case "exclude":
      return "off";
    case "full":
      return "full";
    case "insights":
      return insightsCount > 0 ? "insights" : "off";
    case "include":
    default:
      return includedMode(insightsCount);
  }
}

export function computeSourceSelections(
  existing: Record<string, ContextMode>,
  sources: SourceLike[],
  defaultMode: SourceContextDefault = "include",
): Record<string, ContextMode> {
  const next = { ...existing };
  for (const source of sources) {
    const current = next[source.id];
    if (current === undefined) {
      const isLegacySource = !source.status && !source.command_id;
      if (source.status !== "completed" && !isLegacySource) {
        continue;
      }
      next[source.id] = bulkModeForSource(defaultMode, source.insights_count);
    } else if (
      defaultMode === "include" &&
      current === "full" &&
      source.insights_count > 0
    ) {
      next[source.id] = "insights";
    }
  }
  return next;
}

export function applyBulkSourceContext(
  existing: Record<string, ContextMode>,
  sources: SourceLike[],
  action: SourceContextDefault,
): Record<string, ContextMode> {
  const next = { ...existing };
  for (const source of sources) {
    next[source.id] = bulkModeForSource(action, source.insights_count);
  }
  return next;
}

export type NoteContextDefault = "include" | "exclude";

export interface NoteLike {
  id: string;
}

export function bulkModeForNote(action: NoteContextDefault): NoteContextMode {
  return action === "exclude" ? "off" : "full";
}

export function computeNoteSelections(
  existing: Record<string, NoteContextMode>,
  notes: NoteLike[],
  defaultAction: NoteContextDefault = "include",
): Record<string, NoteContextMode> {
  const next = { ...existing };
  for (const note of notes) {
    if (next[note.id] === undefined) {
      next[note.id] = bulkModeForNote(defaultAction);
    }
  }
  return next;
}

export function applyBulkNoteContext(
  existing: Record<string, NoteContextMode>,
  notes: NoteLike[],
  action: NoteContextDefault,
): Record<string, NoteContextMode> {
  const next = { ...existing };
  for (const note of notes) {
    next[note.id] = bulkModeForNote(action);
  }
  return next;
}

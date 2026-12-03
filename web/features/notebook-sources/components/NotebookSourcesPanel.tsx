"use client";

import { useEffect, useState } from "react";
import { ExternalLink, Play, Sparkles, Users } from "lucide-react";

import { ContextToggle } from "@/features/_upstream/open-notebook";
import Button from "@/shared/ui/Button";

import {
  PARADEE_VOICE_OPTIONS,
  type NotebookSourceContextPayload,
  type NotebookSourceEntry,
  type ParadeeVoiceId,
  type PodcastSpeakerProfile,
} from "../model/types";
import { useNotebookSources } from "../store/useNotebookSources";

export interface NotebookSourcesPanelProps {
  sources: ReadonlyArray<NotebookSourceEntry>;
  onTurnContextChange?: (entries: NotebookSourceContextPayload[]) => void;
  onPodcastProfilesChange?: (profiles: PodcastSpeakerProfile[]) => void;
  onTimestampSelect?: (url: string, seconds: number) => void;
}

const DEFAULT_SPEAKER_PRESETS: ReadonlyArray<{
  name: string;
  voice: ParadeeVoiceId;
  backstory: string;
  personality: string;
}> = [
  {
    name: "Host",
    voice: "af_heart",
    backstory: "Curious science communicator guiding the conversation.",
    personality: "Warm, probing, asks clarifying questions.",
  },
  {
    name: "Analyst",
    voice: "am_puck",
    backstory: "Domain specialist breaking down mechanisms and evidence.",
    personality: "Crisp, analytical, concrete examples.",
  },
  {
    name: "Skeptic",
    voice: "bf_isabella",
    backstory: "Critical reviewer probing edge cases and assumptions.",
    personality: "Sharp, inquisitive, constructive.",
  },
  {
    name: "Practitioner",
    voice: "bm_fable",
    backstory: "Engineer connecting theory to practical application.",
    personality: "Pragmatic, grounded, synthesis-focused.",
  },
];

export function NotebookSourcesPanel({
  sources,
  onTurnContextChange,
  onPodcastProfilesChange,
  onTimestampSelect,
}: NotebookSourcesPanelProps) {
  const {
    transformations,
    insightsBySource,
    modes,
    busySourceId,
    error,
    setSourceMode,
    runTransformation,
    exportInsight,
    turnContextEntries,
  } = useNotebookSources(sources);

  useEffect(() => {
    onTurnContextChange?.(turnContextEntries);
  }, [onTurnContextChange, turnContextEntries]);

  const [selectedTransform, setSelectedTransform] = useState("dense_summary");
  const [speakerCount, setSpeakerCount] = useState(2);
  const [speakers, setSpeakers] = useState<PodcastSpeakerProfile[]>(() =>
    DEFAULT_SPEAKER_PRESETS.slice(0, 2).map((p) => ({ ...p })),
  );
  const [exportStatus, setExportStatus] = useState<Record<string, string>>({});

  const handleSpeakerCountChange = (count: number) => {
    const clamped = Math.max(1, Math.min(4, count));
    setSpeakerCount(clamped);
    const next = DEFAULT_SPEAKER_PRESETS.slice(0, clamped).map((preset, idx) => ({
      ...preset,
      voice: speakers[idx]?.voice ?? preset.voice,
    }));
    setSpeakers(next);
    onPodcastProfilesChange?.(next);
  };

  const handleVoiceChange = (index: number, voice: ParadeeVoiceId) => {
    const next = speakers.map((item, idx) =>
      idx === index ? { ...item, voice } : item,
    );
    setSpeakers(next);
    onPodcastProfilesChange?.(next);
  };

  return (
    <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
          <Sparkles className="h-4 w-4 text-amber-500" />
          <span>Notebook Sources &amp; Transformations</span>
        </div>
        <select
          aria-label="Select transformation"
          value={selectedTransform}
          onChange={(e) => setSelectedTransform(e.target.value)}
          className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs text-slate-800 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
        >
          {(transformations.length > 0
            ? transformations
            : [
                { name: "dense_summary", title: "Dense Summary" },
                { name: "youtube_watch_or_skip", title: "YouTube Watch-or-Skip Triage" },
              ]
          ).map((item) => (
            <option key={item.name} value={item.name}>
              {item.title}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      )}

      <div className="space-y-3">
        {sources.map((source) => {
          const cards = insightsBySource[source.id] ?? [];
          const hasInsights = cards.length > 0 || (source.insightsCount ?? 0) > 0;
          const mode = modes[source.id] ?? "off";
          return (
            <div
              key={source.id}
              className="rounded-lg border border-slate-200 p-3 dark:border-slate-800"
            >
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                    {source.title}
                  </p>
                  {source.url && (
                    <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                      {source.url}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-1.5">
                  <ContextToggle
                    mode={mode}
                    hasInsights={hasInsights}
                    onChange={(nextMode) => setSourceMode(source.id, nextMode)}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={busySourceId === source.id}
                    onClick={() => void runTransformation(source, selectedTransform)}
                  >
                    <Play className="mr-1 h-3 w-3" />
                    <span>{busySourceId === source.id ? "Running..." : "Transform"}</span>
                  </Button>
                </div>
              </div>

              {cards.length > 0 && (
                <div className="mt-3 space-y-2 border-t border-slate-100 pt-2 dark:border-slate-800">
                  {cards.map((card) => (
                    <div
                      key={card.id}
                      className="rounded-md bg-slate-50 p-2.5 text-xs text-slate-700 dark:bg-slate-950/60 dark:text-slate-300"
                    >
                      <div className="mb-1 flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900 dark:text-slate-100">
                          {card.title}
                        </span>
                        <button
                          type="button"
                          onClick={async () => {
                            const res = await exportInsight(card.id);
                            setExportStatus((prev) => ({
                              ...prev,
                              [card.id]: res.obsidian_uri,
                            }));
                          }}
                          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-teal-700 hover:bg-teal-50 dark:text-teal-300 dark:hover:bg-teal-950/40"
                        >
                          <ExternalLink className="h-3 w-3" />
                          <span>Obsidian</span>
                        </button>
                      </div>
                      <p className="whitespace-pre-wrap leading-relaxed">{card.content}</p>
                      {exportStatus[card.id] && (
                        <p className="mt-1 text-[11px] text-emerald-600 dark:text-emerald-400">
                          {exportStatus[card.id]}
                        </p>
                      )}
                      {source.url && onTimestampSelect && /\?t=\d+/.test(card.content) && (
                        <div className="mt-1.5 flex flex-wrap gap-1.5">
                          {Array.from(card.content.matchAll(/\?t=(\d+)/g)).map((m, idx) => {
                            const secs = Number(m[1]);
                            return (
                              <button
                                key={`${card.id}-t-${idx}`}
                                type="button"
                                onClick={() => onTimestampSelect(source.url!, secs)}
                                className="rounded bg-amber-100 px-1.5 py-0.5 text-[11px] font-medium text-amber-800 hover:bg-amber-200 dark:bg-amber-900/40 dark:text-amber-200"
                              >
                                ?t={secs}s
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>

      <div className="space-y-2 border-t border-slate-200 pt-3 dark:border-slate-800">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800 dark:text-slate-200">
            <Users className="h-3.5 w-3.5 text-teal-600" />
            <span>Podcast Speakers (Paradee TTS)</span>
          </div>
          <select
            aria-label="Podcast speaker count"
            value={speakerCount}
            onChange={(e) => handleSpeakerCountChange(Number(e.target.value))}
            className="rounded border border-slate-200 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            {[1, 2, 3, 4].map((count) => (
              <option key={count} value={count}>
                {count} {count === 1 ? "Speaker" : "Speakers"}
              </option>
            ))}
          </select>
        </div>

        <div className="grid gap-2 sm:grid-cols-2">
          {speakers.map((speaker, idx) => (
            <div
              key={speaker.name}
              className="flex items-center justify-between gap-2 rounded-md border border-slate-200 px-2.5 py-1.5 text-xs dark:border-slate-800"
            >
              <span className="font-medium text-slate-800 dark:text-slate-200">
                {speaker.name}
              </span>
              <select
                aria-label={`${speaker.name} Paradee voice`}
                value={speaker.voice}
                onChange={(e) =>
                  handleVoiceChange(idx, e.target.value as ParadeeVoiceId)
                }
                className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-xs dark:border-slate-700 dark:bg-slate-950"
              >
                {PARADEE_VOICE_OPTIONS.map((opt) => (
                  <option key={opt.id} value={opt.id}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

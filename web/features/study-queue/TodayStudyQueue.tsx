"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Clock, Flame, Play, RefreshCw, Video } from "lucide-react";

import { apiFetch } from "@/shared/api/client";

export interface StudyQueueData {
  frontier: {
    path_id: string;
    knowledge_point_id: string;
    knowledge_point_name: string;
    module_name: string;
  } | null;
  overdue_count: number;
  leech_count: number;
  youtube_count: number;
  stale_count: number;
  session_plan: {
    duration_minutes: number;
    launch_url: string;
    blocks: Array<{ minutes: number; kind: string; label: string }>;
  };
}

export function TodayStudyQueue() {
  const [queue, setQueue] = useState<StudyQueueData | null>(null);

  useEffect(() => {
    let active = true;
    void apiFetch("/api/pentagram/study-queue", { method: "GET" })
      .then(async (res) => {
        if (!res.ok) return;
        const data = (await res.json()) as StudyQueueData;
        if (active) setQueue(data);
      })
      .catch(() => {
        // Degrade silently when backend or optional stores are offline
      });
    return () => {
      active = false;
    };
  }, []);

  if (!queue) return null;

  return (
    <section
      aria-label="Today's Study Queue"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-xs shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-center gap-3 text-slate-700 dark:text-slate-200">
        <span className="font-semibold text-slate-900 dark:text-slate-100">
          Today&apos;s Queue
        </span>
        {queue.frontier && (
          <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2.5 py-0.5 font-medium text-teal-800 dark:bg-teal-950/50 dark:text-teal-200">
            <Flame className="h-3 w-3" aria-hidden="true" />
            <span>
              Frontier: {queue.frontier.knowledge_point_name || queue.frontier.knowledge_point_id}
            </span>
          </span>
        )}
        <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 dark:bg-slate-800">
          <Clock className="h-3 w-3" aria-hidden="true" />
          <span>
            {queue.overdue_count} due
            {queue.leech_count > 0 ? ` · ${queue.leech_count} leech` : ""}
          </span>
        </span>
        {queue.youtube_count > 0 && (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-amber-800 dark:bg-amber-950/40 dark:text-amber-200">
            <Video className="h-3 w-3" aria-hidden="true" />
            <span>{queue.youtube_count} video</span>
          </span>
        )}
        {queue.stale_count > 0 && (
          <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2 py-0.5 text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
            <RefreshCw className="h-3 w-3" aria-hidden="true" />
            <span>{queue.stale_count} stale</span>
          </span>
        )}
      </div>

      <Link
        href={queue.session_plan.launch_url}
        className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-1"
      >
        <Play className="h-3 w-3" aria-hidden="true" />
        <span>Start {queue.session_plan.duration_minutes}-Min Active Session</span>
      </Link>
    </section>
  );
}

"use client";

import { useState, type ReactNode } from "react";
import { Lock, Unlock } from "lucide-react";

export type LadderStage = "worked" | "faded" | "cold";

export interface AttemptFirstLockProps {
  enabled: boolean;
  hintsEnabled?: boolean;
  ladderStage?: LadderStage;
  hintText?: string;
  solutionContent: ReactNode;
  onSubmitAttempt: (attempt: string) => void;
  minChars?: number;
}

const LADDER_STEPS: ReadonlyArray<{ id: LadderStage; label: string }> = [
  { id: "worked", label: "Worked" },
  { id: "faded", label: "Faded" },
  { id: "cold", label: "Unassisted" },
];

export function AttemptFirstLock({
  enabled,
  hintsEnabled = true,
  ladderStage = "worked",
  hintText,
  solutionContent,
  onSubmitAttempt,
  minChars = 3,
}: AttemptFirstLockProps) {
  const [draft, setDraft] = useState("");
  const [unlocked, setUnlocked] = useState(!enabled);
  const [showHint, setShowHint] = useState(false);

  const isUnlocked = !enabled || unlocked;
  const activeStepIdx = LADDER_STEPS.findIndex((s) => s.id === ladderStage);

  const handleSubmit = () => {
    const trimmed = draft.trim();
    if (trimmed.length < minChars) return;
    setUnlocked(true);
    onSubmitAttempt(trimmed);
  };

  return (
    <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div
          className="flex items-center gap-1.5"
          aria-label="Worked to Unassisted mastery ladder"
        >
          {LADDER_STEPS.map((step, idx) => {
            const current = step.id === ladderStage;
            const done = idx < activeStepIdx;
            return (
              <span
                key={step.id}
                aria-current={current ? "step" : undefined}
                className={
                  current
                    ? "rounded-full bg-teal-600 px-2.5 py-0.5 text-[11px] font-medium text-white"
                    : done
                      ? "rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-medium text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200"
                      : "rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                }
              >
                {step.label}
              </span>
            );
          })}
        </div>

        <span className="inline-flex items-center gap-1 text-xs font-medium text-slate-600 dark:text-slate-300">
          {isUnlocked ? (
            <>
              <Unlock className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" />
              <span>Solution unlocked</span>
            </>
          ) : (
            <>
              <Lock className="h-3.5 w-3.5 text-amber-600" aria-hidden="true" />
              <span>Attempt required</span>
            </>
          )}
        </span>
      </div>

      {!isUnlocked && (
        <div className="space-y-2">
          <label
            htmlFor="attempt-first-input"
            className="block text-xs font-medium text-slate-700 dark:text-slate-200"
          >
            Write your independent attempt first to unlock the worked solution.
          </label>
          <textarea
            id="attempt-first-input"
            rows={3}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Sketch your reasoning, formula, or answer…"
            className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
          />
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={draft.trim().length < minChars}
              onClick={handleSubmit}
              className="rounded-md bg-teal-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-teal-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-50"
            >
              Submit attempt &amp; reveal
            </button>
            {hintsEnabled && hintText && (
              <button
                type="button"
                aria-expanded={showHint}
                onClick={() => setShowHint((v) => !v)}
                className="rounded-md border border-slate-300 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                {showHint ? "Hide hint" : "Show hint"}
              </button>
            )}
          </div>
          {hintsEnabled && showHint && hintText && (
            <div className="rounded-md border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/30 dark:text-amber-100">
              {hintText}
            </div>
          )}
        </div>
      )}

      {isUnlocked && (
        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-800/50 dark:text-slate-100">
          {solutionContent}
        </div>
      )}
    </div>
  );
}
